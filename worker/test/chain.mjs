// Lab client: the built Worker against the ingress container. See lab/ingress.inc.sh.
import assert from "node:assert/strict";
import { post, sample, tunnel, worker } from "./harness.mjs";

const { TARGET, TOKEN, INGRESS_KEY } = process.env;
const SAMPLES = "/api/v2/agent/samples";
const edge = await worker(tunnel(7000, [], TARGET), INGRESS_KEY, 10000);
const canary = { "X-Canary": "DIP_LOG_CANARY" };
const send = async (body, token = TOKEN) => {
  const response = await edge.fetch(SAMPLES, post(token, body, canary));
  await response.arrayBuffer();
  return response.status;
};
const view = async () => {
  const response = await edge.fetch("/live.json");
  return response.status === 200 ? response.json() : response.body?.cancel();
};

try {
  // 502 until the tunnel is up, then 503 while old signatures could be valid.
  for (let i = 0; !(await view()); i++) {
    assert.ok(i < 80, "Ingress did not become ready");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  // The store accepts one sample per 15-second slot. Use an unused one.
  if (["deliver", "recover"].includes(process.argv[2]))
    await new Promise((r) => setTimeout(r, 15050 - (Date.now() % 15000)));
  const body = sample();
  switch (process.argv[2]) {
    case "deliver":
    case "recover":
      assert.deepEqual(await view(), {
        heartbeat: null,
        agent: null,
        points: [],
        queries: [],
        since: null,
        incidents: [],
        details: [],
        outages: [],
        schedule: null,
      });
      assert.equal(await send(body, "a".repeat(43)), 401);
      assert.equal(await send(body), 201);
      assert.equal(await send(body), 200);
      assert.deepEqual(
        (await view()).points.map((point) => point.slice(1, 3)),
        [[8, 3]],
      );
      break;
    case "untrusted":
      assert.equal(await send(body), 502);
      break;
    case "revoked":
      assert.equal(await send(body), 401);
      break;
    default:
      throw new Error("Unknown step");
  }
  console.log("Verified chain step: " + process.argv[2]);
} finally {
  await edge.stop();
}
