// Separate scheduled Worker. No fetch handler, storage, customer data or retries.
import { bounded } from "./bounded.ts";

const FEED = "https://dip-ingress.dip-staging-741e6515.workers.dev/live.json";
const GATEWAY =
  "https://otlp-gateway-prod-ap-northeast-1.aws-ap-northeast-2-0.grafana.net/otlp/v1/metrics";
const MIME = "application/x-protobuf";
type Env = { DIP_OTLP_INSTANCE: string; DIP_OTLP_TOKEN?: string };
type Point = [string, number];

function count(x: unknown): number {
  if (typeof x !== "number" || !Number.isSafeInteger(x) || x < 0)
    throw Error("Invalid counter");
  return x;
}

async function probe(): Promise<Point[]> {
  const start = Date.now();
  try {
    const res = await fetch(FEED, {
      redirect: "manual",
      signal: AbortSignal.timeout(5000),
      headers: { Accept: "application/json" },
    });
    const data = await bounded(res.body, 8192);
    if (
      res.status !== 200 ||
      !data ||
      res.headers.get("content-type")?.split(";")[0] !== "application/json"
    )
      throw Error("Feed unavailable");
    const { heartbeat, agent, points } = JSON.parse(
      new TextDecoder().decode(data),
    );
    if (!Array.isArray(points) || points.length > 41)
      throw Error("Invalid history");
    const samples: Point[] = [
      ["feed_success", 1],
      ["feed_duration_seconds", (Date.now() - start) / 1000],
    ];
    if (points.length) {
      const last = points.at(-1);
      if (!Array.isArray(last)) throw Error("Invalid observation");
      samples.push(["sample_age_seconds", count(last[0])]);
    }
    if (heartbeat !== null || agent !== null) {
      if (
        !Array.isArray(agent) ||
        agent.length !== 4 ||
        typeof agent[3] !== "boolean"
      )
        throw Error("Invalid heartbeat");
      samples.push(
        ["agent_heartbeat_age_seconds", count(heartbeat)],
        ["agent_queued_samples", count(agent[1])],
        ["agent_dropped_samples", count(agent[2])],
        ["agent_storage_error", Number(agent[3])],
      );
    }
    return samples;
  } catch {
    return [["feed_success", 0]];
  }
}

// Only length-delimited fields with short tags and payloads below 16 KiB.
// Cross-checked against the official Python OTLP decoder in the lab.
function field(id: number, bytes: number[]): number[] {
  const n = bytes.length;
  if (n >= 16384) throw Error("Oversize");
  return [8 * id + 2, ...(n < 128 ? [n] : [(n & 127) | 128, n >> 7]), ...bytes];
}
const stringField = (id: number, value: string) =>
  field(id, [...new TextEncoder().encode(value)]);
function encode(samples: Point[]): Uint8Array {
  const label = field(7, [
    ...stringField(1, "environment"),
    ...field(2, stringField(1, "staging")),
  ]);
  const fixed = new DataView(new ArrayBuffer(16));
  fixed.setBigUint64(0, BigInt(Date.now()) * 1000000n, true);
  const metrics = samples.flatMap(([name, value]) => {
    fixed.setFloat64(8, value, true);
    const point = [
      ...label,
      25,
      ...new Uint8Array(fixed.buffer, 0, 8),
      33,
      ...new Uint8Array(fixed.buffer, 8, 8),
    ];
    return field(2, [
      ...stringField(1, "dip_" + name),
      ...field(5, field(1, point)),
    ]);
  });
  return new Uint8Array(
    field(
      1,
      field(2, [...field(1, stringField(1, "dip.platform")), ...metrics]),
    ),
  );
}

export default {
  async scheduled(event: ScheduledController, env: Env): Promise<void> {
    event.noRetry();
    if (!env.DIP_OTLP_TOKEN) return;
    if (!/^\d+$/.test(env.DIP_OTLP_INSTANCE))
      throw Error("Missing metrics credentials");
    const samples = await probe();
    const response = await fetch(GATEWAY, {
      method: "POST",
      redirect: "manual",
      signal: AbortSignal.timeout(8000),
      headers: {
        "Content-Type": MIME,
        Authorization:
          "Basic " + btoa(env.DIP_OTLP_INSTANCE + ":" + env.DIP_OTLP_TOKEN),
      },
      body: encode(samples),
    });
    const result = await bounded(response.body, 8192);
    // Empty ExportMetricsServiceResponse, possibly with an empty partial_success.
    if (
      response.status !== 200 ||
      response.headers.get("content-type")?.split(";")[0] !== MIME ||
      !result ||
      (result.length !== 0 &&
        !(result.length === 2 && result[0] === 10 && result[1] === 0))
    )
      throw Error("Metrics submission not confirmed");
  },
} satisfies ExportedHandler<Env>;
