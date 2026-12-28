import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/platform.ts";

const env = { DIP_OTLP_INSTANCE: "123", DIP_OTLP_TOKEN: "test-only" };
const live = { heartbeat: 4, agent: ["private", 2, 0, false], points: [[9]] };
const mime = "application/x-protobuf";
async function run(t, feed, credentials = env, result = "") {
  let calls = 0,
    disabled = false,
    payload;
  t.mock.method(globalThis, "fetch", async (url, opts) => {
    assert.equal(opts.redirect, "manual");
    if (++calls === 1) {
      assert.equal(
        url,
        "https://dip-ingress.dip-staging-741e6515.workers.dev/live.json",
      );
      assert.deepEqual(opts.headers, { Accept: "application/json" });
      return Response.json(feed);
    }
    assert.equal(
      url,
      "https://otlp-gateway-prod-ap-northeast-1.aws-ap-northeast-2-0.grafana.net/otlp/v1/metrics",
    );
    assert.equal(opts.method, "POST");
    assert.equal(opts.headers.Authorization, "Basic " + btoa("123:test-only"));
    assert.equal(opts.headers["Content-Type"], mime);
    payload = Buffer.from(opts.body).toString("latin1");
    assert.doesNotMatch(payload, /private|test-only/);
    return new Response(result, { headers: { "Content-Type": mime } });
  });
  await worker.scheduled(
    {
      noRetry() {
        disabled = true;
      },
    },
    credentials,
  );
  assert.ok(disabled);
  assert.equal(calls, credentials.DIP_OTLP_TOKEN ? 2 : 0);
  return payload?.match(/dip_[a-z_]+/g);
}

test("only seven public gauges including observed zeros", async (t) => {
  assert.deepEqual(await run(t, live), [
    "dip_feed_success",
    "dip_feed_duration_seconds",
    "dip_sample_age_seconds",
    "dip_agent_heartbeat_age_seconds",
    "dip_agent_queued_samples",
    "dip_agent_dropped_samples",
    "dip_agent_storage_error",
  ]);
});
test("no requests before provisioning", async (t) => {
  assert.equal(await run(t, live, {}), undefined);
});
test("missing observations stay absent", async (t) => {
  assert.deepEqual(await run(t, { heartbeat: null, agent: null, points: [] }), [
    "dip_feed_success",
    "dip_feed_duration_seconds",
  ]);
});
for (const feed of [
  { ...live, agent: [0, -1, 2, false] },
  { ...live, extra: "x".repeat(8192) },
]) {
  test("invalid or oversized feed reports failure only", async (t) => {
    assert.deepEqual(await run(t, feed), ["dip_feed_success"]);
  });
}
test("unconfirmed gateway response fails", async (t) => {
  await assert.rejects(
    run(t, live, env, "private"),
    /submission not confirmed/,
  );
});

test("workerd executes the scheduled bundle without following redirects", async () => {
  const { Miniflare, convertV4MiniflareOptions } = await import("miniflare");
  const methods = [];
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      cf: false,
      name: "dip-platform-metrics",
      modules: true,
      scriptPath: "dist/platform/platform.js",
      compatibilityDate: "2026-12-17",
      compatibilityFlags: ["global_fetch_strictly_public"],
      bindings: env,
      outboundService: async (request) => {
        methods.push(request.method);
        if (request.method === "GET")
          return Response.redirect("https://invalid.example/");
        assert.doesNotMatch(
          await request.text(),
          /dip_agent|dip_sample|dip_feed_duration/,
        );
        return new Response("", { headers: { "content-type": mime } });
      },
    }),
  );
  try {
    const service = await mf.getWorker("dip-platform-metrics");
    const outcome = await service.scheduled({ cron: "* * * * *" });
    assert.equal(outcome.outcome, "ok");
    assert.equal(outcome.noRetry, true);
    assert.deepEqual(methods, ["GET", "POST"]);
  } finally {
    await mf.dispose();
  }
});
