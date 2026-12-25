// Edge behavior against a scripted gateway. See interop.test.mjs for the real one.
import assert from "node:assert/strict";
import { after, before, beforeEach, describe, test } from "node:test";
import { Response } from "miniflare";
import { network } from "../src/index.ts";
import { HOST, newKey, newToken, post, worker } from "./harness.mjs";

const BEAT = "/api/v2/agent/heartbeat";
const SAMPLES = "/api/v2/agent/samples";
const token = newToken();
const key = newKey("k1");
let edge, seen, answer;

const gateway = async (request) => {
  seen.push({
    url: request.url,
    headers: Object.fromEntries(request.headers),
    body: await request.text(),
  });
  return answer();
};
const json = (value, status = 200) =>
  new Response(JSON.stringify(value), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Set-Cookie": "leak=1",
      Server: "internal",
    },
  });

describe("edge", () => {
  before(async () => (edge = await worker(gateway, key, 10000)));
  after(() => edge.stop());
  beforeEach(() => {
    seen = [];
    answer = () => json({ heartbeat: null, points: [] });
  });
  const status = async (...args) => {
    const response = await edge.fetch(...args);
    await response.arrayBuffer();
    return response.status;
  };

  test("live view passes with fixed headers only", async () => {
    const response = await edge.fetch("/live.json");
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { heartbeat: null, points: [] });
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(response.headers.get("set-cookie"), null);
    assert.equal(response.headers.get("server"), null);
    // The hosted agent trusts a status only with this marker.
    assert.equal(
      (await edge.fetch(BEAT, post(token, "{}"))).headers.get("x-dip-ingress"),
      "1",
    );
  });

  test("the page and its assets come from Cloudflare, not the gateway", async () => {
    for (const [path, type] of [
      ["/", "text/html"],
      ["/demo.js", "text/javascript"],
      ["/demo.css", "text/css"],
      ["/style.css", "text/css"],
    ]) {
      const response = await edge.fetch(path);
      await response.arrayBuffer();
      assert.equal(response.status, 200);
      assert.ok(response.headers.get("content-type").startsWith(type));
      assert.match(
        response.headers.get("content-security-policy"),
        /default-src 'none'.*frame-ancestors 'none'/,
      );
    }
    assert.equal(seen.length, 0);
  });

  test("only listed routes and methods", async () => {
    for (const path of [
      "/api/v1/health",
      "/api/v2/agent",
      BEAT + "/",
      BEAT + "?a=1",
      "/live.json?",
      "/live%2ejson",
      "/api//v2/agent/heartbeat",
      "/ready",
      "/metrics",
      "/_headers",
      "/__proto__",
      "/api/constructor",
    ])
      assert.equal(await status(path), 404, path);
    assert.equal(await status("/live.json", { method: "POST" }), 405);
    assert.equal(await status("/live.json", { method: "HEAD" }), 405);
    for (const method of ["GET", "PUT", "DELETE", "OPTIONS"])
      assert.equal(await status(BEAT, { method }), 405, method);
    assert.equal(seen.length, 0);
  });

  test("credential, origin and content rules", async () => {
    const send = (extra) => status(BEAT, post(token, "{}", extra));
    assert.equal(await send({ Authorization: "" }), 401);
    assert.equal(await send({ Authorization: "Basic abc" }), 401);
    assert.equal(await send({ Authorization: "Bearer short" }), 401);
    assert.equal(await send({ Cookie: "a=1" }), 401);
    assert.equal(await send({ Origin: "https://example.test" }), 401);
    assert.equal(await send({ "Content-Type": "text/plain" }), 415);
    assert.equal(await send({ "Content-Encoding": "gzip" }), 415);
    assert.equal(seen.length, 0);
  });

  test("oversized payloads, declared or streamed", async () => {
    for (const [path, limit] of [
      [BEAT, 2048],
      [SAMPLES, 20480],
    ]) {
      answer = () => new Response(null, { status: 201 });
      assert.equal(await status(path, post(token, "x".repeat(limit))), 201);
      const large = "x".repeat(limit + 1);
      assert.equal(await status(path, post(token, large)), 413);
      const stream = new ReadableStream({
        start(controller) {
          for (const c of [large.slice(0, limit), "x"])
            controller.enqueue(new TextEncoder().encode(c));
          controller.close();
        },
      });
      const init = { ...post(token, stream), duplex: "half" };
      assert.equal(await status(path, init), 413);
    }
    assert.equal(seen.length, 2);
  });

  test("caller headers never reach the gateway", async () => {
    answer = () => new Response(null, { status: 201 });
    const spoofed = {
      "X-DIP-Client": "198.51.100.1",
      "X-DIP-Signature": "0".repeat(64),
      "X-DIP-Key": "k9",
      "X-Forwarded-For": "198.51.100.1",
      "X-Real-IP": "198.51.100.1",
      Forwarded: "for=198.51.100.1",
      "X-Canary": "DIP_LOG_CANARY",
    };
    assert.equal(await status(BEAT, post(token, "{}", spoofed)), 201);
    const [{ headers, url, body }] = seen;
    assert.equal(url, "http://gateway.dip.internal" + BEAT);
    assert.equal(body, "{}");
    assert.equal(headers["x-dip-client"], "192.0.2.10");
    assert.equal(headers["x-dip-key"], "k1");
    assert.match(headers["x-dip-signature"], /^[a-f0-9]{64}$/);
    const sent = JSON.stringify(headers);
    assert.ok(!sent.includes("198.51.100.1") && !sent.includes("CANARY"));
  });

  test("a caller cannot choose the destination", async () => {
    const headers = {
      Host: "169.254.169.254",
      "X-Forwarded-Host": "evil.test",
    };
    assert.notEqual(await status("/live.json", { headers }), 500);
    for (const { url } of seen)
      assert.equal(url, "http://gateway.dip.internal/live.json");
  });

  test("only the pinned HTTPS authority", async () => {
    for (const origin of [
      "http://" + HOST,
      "https://other.example.workers.dev",
      "https://" + HOST + ":8443",
    ])
      assert.equal(await status("/live.json", { origin }), 502, origin);
    assert.equal(seen.length, 0);
  });

  test("a missing or malformed client address fails closed", async () => {
    for (const client of ["unknown", "192.0.2.1, 192.0.2.2"])
      assert.equal(await status("/live.json", { client }), 502);
    assert.equal(seen.length, 0);
  });

  test("gateway statuses are filtered", async () => {
    for (const code of [201, 200, 401, 409, 413, 415, 422, 428, 429, 503]) {
      answer = () => new Response("private detail", { status: code });
      const response = await edge.fetch(BEAT, post(token, "{}"));
      assert.equal(response.status, code);
      assert.equal(await response.text(), "");
    }
    // 403 here is an ingress fault. An agent would drop its credential on 403.
    for (const code of [403, 404, 500, 204]) {
      answer = () => new Response(null, { status: code });
      assert.equal(await status(BEAT, post(token, "{}")), 502, String(code));
    }
    answer = () =>
      new Response(null, {
        status: 302,
        headers: { Location: "https://a.test" },
      });
    assert.equal(await status("/live.json"), 502);
    assert.equal(await status(BEAT, post(token, "{}")), 502);
  });

  test("tunnel or certificate failure is a plain 502", async () => {
    answer = () => {
      throw new Error("TLS certificate verify failed for 10.0.0.1");
    };
    const response = await edge.fetch("/live.json");
    assert.equal(response.status, 502);
    assert.equal(await response.text(), "");
  });

  test("oversized or mistyped views are refused", async () => {
    answer = () => json("x".repeat(9000));
    assert.equal(await status("/live.json"), 502);
    answer = () =>
      new Response("<p>", { headers: { "Content-Type": "text/html" } });
    assert.equal(await status("/live.json"), 502);
  });

  test("a slow gateway times out", { timeout: 15000 }, async () => {
    answer = () => new Promise((r) => setTimeout(() => r(json({})), 9500));
    const begin = Date.now();
    assert.equal(await status("/live.json"), 502);
    assert.ok(Date.now() - begin < 9400);
  });

  test("nothing sensitive is logged", () => {
    const logs = edge.logs.join("");
    for (const value of [token, key, key.slice(3), "192.0.2.10", "CANARY"])
      assert.ok(!logs.includes(value));
  });
});

test("a malformed key fails closed", async () => {
  seen = [];
  const broken = await worker(gateway, "k1.short", 10000);
  try {
    const response = await broken.fetch("/live.json");
    assert.equal(response.status, 502);
    assert.equal(seen.length, 0);
    assert.ok(!broken.logs.join("").includes("k1.short"));
  } finally {
    await broken.stop();
  }
});

test("template rate limits, per source then global", async () => {
  answer = () => json({});
  seen = [];
  const limited = await worker(gateway, key);
  const count = async (total, client) => {
    const codes = await Promise.all(
      Array.from({ length: total }, async (_, i) => {
        const response = await limited.fetch("/live.json", {
          client: client(i),
        });
        await response.arrayBuffer();
        if (response.status === 429)
          assert.equal(response.headers.get("retry-after"), "10");
        return response.status;
      }),
    );
    return codes.filter((code) => code === 200).length;
  };
  try {
    // The window is aligned to the clock. Start just after a boundary.
    await new Promise((r) => setTimeout(r, 10050 - (Date.now() % 10000)));
    assert.equal(await count(60, () => "192.0.2.10"), 40);
    // One /64 is one source.
    assert.equal(await count(60, (i) => `2001:db8:0:1::${i + 1}`), 40);
    assert.equal(await count(150, (i) => `198.51.100.${i + 1}`), 120);
    assert.equal(seen.length, 200);
    const write = await limited.fetch(BEAT, post(token, "{}"));
    await write.arrayBuffer();
    assert.notEqual(write.status, 429); // Reads cannot starve writes.
  } finally {
    await limited.stop();
  }
});

test("IPv6 sources group by /64 in any notation", () => {
  assert.equal(network("192.0.2.1"), "192.0.2.1");
  for (const value of [
    "2001:db8:0:1::1",
    "2001:0db8:0000:0001:ffff::",
    "2001:DB8:0:1:1:2:3:4",
  ])
    assert.equal(network(value), "2001:db8:0:1");
  assert.equal(network("2001:db8::1"), "2001:db8:0:0");
  assert.equal(network("::1"), "0:0:0:0");
});
