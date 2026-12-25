import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { importKey, nonce, sign } from "../src/sign.ts";

const vectors = JSON.parse(
  readFileSync(new URL("vectors.json", import.meta.url)),
);

for (const { name, signature, body, ...claim } of vectors.valid)
  test("shared vector: " + name, async () => {
    const headers = await sign(await importKey(vectors.key), {
      ...claim,
      body: new TextEncoder().encode(body),
    });
    assert.equal(headers["X-DIP-Signature"], signature);
    assert.equal(headers["X-DIP-Key"], "synthetic-1");
  });

test("nonces are 128-bit base64url and do not repeat", () => {
  const seen = new Set(Array.from({ length: 1000 }, nonce));
  assert.equal(seen.size, 1000);
  for (const value of seen) assert.match(value, /^[A-Za-z0-9_-]{22}$/);
});

test("malformed keys fail without echoing the value", async () => {
  for (const value of ["", "k1", "k1.short", "K1." + "a".repeat(43)])
    await assert.rejects(importKey(value), (error) => {
      assert.ok(!value || !error.message.includes(value));
      return true;
    });
});

test("a deployment needs an explicit configuration", () => {
  // Dry run: even a regression here uploads nothing.
  const result = spawnSync("npx", ["wrangler", "deploy", "--dry-run"], {
    cwd: new URL("..", import.meta.url),
    encoding: "utf8",
  });
  assert.notEqual(result.status, 0);
  assert.match(result.stdout + result.stderr, /use-an-explicit-config/);
});
