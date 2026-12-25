// The built Worker in workerd, wired to a stand-in for the VPC Service.
import { spawn } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { once } from "node:events";
import { request as httpRequest } from "node:http";
import { connect, createServer } from "node:net";
import { fileURLToPath } from "node:url";
import { convertV4MiniflareOptions, Miniflare, Response } from "miniflare";
import { unstable_getMiniflareWorkerOptions as options } from "wrangler";

const at = (path) => fileURLToPath(new URL(path, import.meta.url));
export const HOST = "dip-ingress.example.workers.dev";
export const newKey = (name) =>
  name + "." + randomBytes(32).toString("base64url");
export const newToken = () => randomBytes(32).toString("base64url");

/** limits: override the template's rate limits, for tests that need room. */
export async function worker(gateway, key, limits) {
  // Read the real template so that the tests cover its bindings and routes.
  const { workerOptions } = options(at("../wrangler.template.jsonc"));
  const ratelimits = Object.fromEntries(
    Object.entries(workerOptions.ratelimits).map(([name, value]) => [
      name,
      limits ? { ...value, simple: { limit: limits, period: 10 } } : value,
    ]),
  );
  const logs = [];
  const { bindings, compatibilityDate, assets } = workerOptions;
  const mf = new Miniflare(
    convertV4MiniflareOptions({
      cf: false, // No request.cf download.
      name: "dip-ingress",
      modules: true,
      scriptPath: at("../dist/index.js"),
      compatibilityDate,
      assets,
      ratelimits,
      bindings: { ...bindings, DIP_INGRESS_KEY: key },
      serviceBindings: { GATEWAY: gateway },
      handleStructuredLogs: (log) => logs.push(JSON.stringify(log)),
    }),
  );
  await mf.ready;
  return {
    logs,
    stop: () => mf.dispose(),
    fetch: (
      path,
      {
        client = "192.0.2.10",
        origin = "https://" + HOST,
        headers,
        ...init
      } = {},
    ) =>
      mf.dispatchFetch(origin + path, {
        redirect: "manual",
        ...init,
        headers: { "CF-Connecting-IP": client, ...headers },
      }),
  };
}

export async function freePort() {
  const server = createServer().listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address();
  server.close();
  await once(server, "close");
  return port;
}

/** Deliver like cloudflared: plain HTTP over loopback, headers unchanged. */
export const tunnel = (port, seen = [], host = "127.0.0.1") =>
  async function (request) {
    const url = new URL(request.url);
    const body = Buffer.from(await request.arrayBuffer());
    const headers = Object.fromEntries(request.headers);
    delete headers["transfer-encoding"];
    seen.push({ url: request.url, method: request.method, headers, body });
    return new Promise((resolve, reject) => {
      httpRequest(
        {
          host,
          port,
          path: url.pathname + url.search,
          method: request.method,
          headers: {
            ...headers,
            host: url.host,
            "content-length": body.length,
          },
        },
        async (response) => {
          const chunks = [];
          for await (const chunk of response) chunks.push(chunk);
          resolve(
            new Response(Buffer.concat(chunks), {
              status: response.statusCode,
              headers: {
                "Content-Type": response.headers["content-type"] ?? "",
              },
            }),
          );
        },
      )
        .on("error", reject)
        .end(body);
    });
  };

/** Start the Python gateway from this repository. */
export async function python(port, keys, token, ...flags) {
  const child = spawn(
    process.env.DIP_PYTHON ?? at("../../.venv/bin/python"),
    ["-m", "worker.test.gateway", ...flags],
    {
      cwd: at("../.."),
      env: {
        PATH: process.env.PATH,
        HOST,
        PORT: String(port),
        KEYS: keys.join(","),
        DIGEST: createHash("sha256").update(token).digest("hex"),
      },
    },
  );
  const logs = [];
  for (const stream of [child.stdout, child.stderr])
    stream.on("data", (data) => logs.push(String(data)));
  for (let i = 0; ; i++) {
    const socket = connect(port, "127.0.0.1");
    const up = await new Promise((resolve) =>
      socket
        .once("connect", () => resolve(true))
        .once("error", () => resolve()),
    );
    socket.destroy();
    if (up) break;
    if (i > 100 || child.exitCode !== null)
      throw new Error("Gateway did not start: " + logs.join(""));
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  return {
    logs,
    revoke: () => child.kill("SIGUSR1"),
    async stop() {
      if (child.exitCode !== null || child.signalCode) return;
      child.kill("SIGTERM");
      await once(child, "exit");
    },
  };
}

const event = () => ({
  version: 2,
  engine: "postgresql",
  event_id: randomBytes(16).toString("hex"),
  epoch: randomBytes(16).toString("hex"),
  sequence: Date.now() * 1000,
  observed: Math.floor(Date.now() / 1000),
  status: "available",
});

export const heartbeat = () =>
  JSON.stringify({
    ...event(),
    poll: 1,
    queued: 0,
    oldest_seconds: 0,
    dropped: 0,
    storage_error: false,
  });

export function sample(active = 8) {
  const common = event();
  return JSON.stringify({
    ...common,
    tick: 1,
    commits: 1,
    rollbacks: 0,
    restart: 10,
    scope: "database",
    target_time: common.observed,
    activity: "available",
    active,
    waits: 3,
  });
}

export const post = (token, body, extra) => ({
  method: "POST",
  body,
  headers: {
    Authorization: "Bearer " + token,
    "Content-Type": "application/json",
    ...extra,
  },
});
