// Worker in workerd to the Python gateway over loopback.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import {
  freePort,
  newKey,
  newToken,
  post,
  python,
  sample,
  tunnel,
  worker,
} from "./harness.mjs";

const SAMPLES = "/api/v2/agent/samples";
const [oldKey, nextKey, token] = [newKey("k1"), newKey("k2"), newToken()];
const seen = [];
let edge, gateway, port;

const send = async (body, using = token) => {
  const response = await edge.fetch(SAMPLES, post(using, body));
  await response.arrayBuffer();
  return response.status;
};
const view = async () => (await edge.fetch("/live.json")).json();

before(async () => {
  port = await freePort();
  gateway = await python(port, [oldKey], token, "--warm");
  edge = await worker(tunnel(port, seen), oldKey, 10000);
});
after(async () => {
  await edge?.stop();
  await gateway?.stop();
});

test("the Python gateway accepts Worker signatures", async () => {
  const body = sample();
  assert.equal(await send(body), 201);
  assert.equal(await send(body), 200); // Same event, new signature.
  assert.deepEqual(
    (await view()).points.map((p) => p.slice(1, 3)),
    [[8, 3]],
  );
});

test("an unknown installation token is refused", async () => {
  assert.equal(await send(sample(), newToken()), 401);
});

test("a captured request cannot be replayed or edited", async () => {
  assert.equal(await send(sample()), 201);
  const { url, headers, body } = seen.at(-1);
  const replay = (changed) =>
    tunnel(port)(new Request(url, { method: "POST", headers, body: changed }));
  assert.equal((await replay(body)).status, 403);
  assert.equal((await replay(sample())).status, 403);
});

test("key rotation without rejected requests", async () => {
  // Gateway learns the next key, the Worker switches, the old key leaves.
  await gateway.stop();
  gateway = await python(port, [oldKey, nextKey], token, "--warm");
  assert.equal(await send(sample()), 201);
  await edge.stop();
  edge = await worker(tunnel(port, seen), nextKey, 10000);
  assert.equal(await send(sample()), 201);
  await gateway.stop();
  gateway = await python(port, [nextKey], token, "--warm");
  assert.equal(await send(sample()), 201);
  const stale = await worker(tunnel(port), oldKey, 10000);
  try {
    const response = await stale.fetch(SAMPLES, post(token, sample()));
    await response.arrayBuffer();
    assert.equal(response.status, 502); // Never 403 to an agent.
  } finally {
    await stale.stop();
  }
});

test("restart loses no agent data", { timeout: 30000 }, async () => {
  const body = sample();
  await gateway.stop();
  assert.equal(await send(body), 502);
  gateway = await python(port, [nextKey], token);
  assert.equal(await send(body), 503); // Replay window of the old process.
  await new Promise((resolve) => setTimeout(resolve, 7000));
  assert.equal(await send(body), 201);
});

test("revocation reaches the agent", async () => {
  gateway.revoke();
  await new Promise((resolve) => setTimeout(resolve, 100));
  assert.equal(await send(sample()), 401);
});

test("no credential, signature or address in either log", () => {
  const logs = [...edge.logs, ...gateway.logs].join("");
  const signature = seen.at(-1).headers["x-dip-signature"];
  for (const value of [token, oldKey, nextKey, signature, "192.0.2.10"])
    assert.ok(!logs.includes(value));
});
