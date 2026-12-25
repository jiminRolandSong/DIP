// Public edge of the synthetic demo. Allowlist, limit, sign, forward. Never log.
import { importKey, nonce, sign, type Key } from "./sign.ts";

interface Env {
  PUBLIC_HOST: string;
  DIP_INGRESS_KEY: string;
  GATEWAY: Fetcher;
  SOURCE_READS: RateLimit;
  SOURCE_WRITES: RateLimit;
  ALL_READS: RateLimit;
  ALL_WRITES: RateLimit;
}

// The VPC Service picks the destination. This only sets Host.
const UPSTREAM = "http://gateway.dip.internal";
const ROUTES: Record<string, { method: "GET" | "POST"; limit: number }> = {
  "/live.json": { method: "GET", limit: 0 },
  "/api/v2/agent/heartbeat": { method: "POST", limit: 2048 },
  "/api/v2/agent/samples": { method: "POST", limit: 20480 },
};
// The gateway answers 403 to a bad signature. That is our fault, not the
// caller's, and an agent would discard its credential. Report it as 502.
const PASS = new Set([200, 201, 401, 409, 413, 415, 422, 428, 429, 503]);
const VIEW_LIMIT = 8192;
const SECURITY = {
  "Cache-Control": "no-store",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Strict-Transport-Security": "max-age=86400",
};

// Tells the hosted agent that this Worker answered, not a Cloudflare error page.
const MARKER = { "X-DIP-Ingress": "1" };

const reply = (status: number, extra?: Record<string, string>) =>
  new Response(null, { status, headers: { ...SECURITY, ...MARKER, ...extra } });

let cached: { value: string; key: Promise<Key> } | undefined;
function currentKey(value: string): Promise<Key> {
  if (cached?.value !== value) cached = { value, key: importKey(value) };
  return cached.key;
}

/** Read at most limit bytes. Null when the stream is longer. */
async function bounded(
  stream: ReadableStream<Uint8Array> | null,
  limit: number,
): Promise<Uint8Array | null> {
  const chunks: Uint8Array[] = [];
  let size = 0;
  if (stream)
    for await (const chunk of stream) {
      size += chunk.byteLength;
      if (size > limit) return null;
      chunks.push(chunk);
    }
  const body = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}

/** Quota subject. One IPv6 subscriber controls at least a /64. */
export function network(client: string): string {
  if (!client.includes(":")) return client;
  const [head = "", tail] = client.toLowerCase().split("::");
  const left = head ? head.split(":") : [];
  const right = tail ? tail.split(":") : [];
  // An embedded IPv4 tail takes two groups.
  const width = (part: string[]) =>
    part.reduce((n, group) => n + (group.includes(".") ? 2 : 1), 0);
  const zeros =
    tail === undefined ? 0 : Math.max(0, 8 - width(left) - width(right));
  return [...left, ...Array<string>(zeros).fill("0"), ...right]
    .slice(0, 4)
    .map((group) => group.replace(/^0+(?=.)/, ""))
    .join(":");
}

async function handle(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const h = request.headers;
  if (url.protocol !== "https:" || url.host !== env.PUBLIC_HOST)
    return reply(502); // A setup fault. An agent treats 403 as revocation.
  const route = Object.hasOwn(ROUTES, url.pathname)
    ? ROUTES[url.pathname]
    : undefined;
  if (!route || request.url.includes("?")) return reply(404);
  if (request.method !== route.method)
    return reply(405, { Allow: route.method });

  // Cloudflare sets this header. X-Forwarded-For and friends are never read.
  const client = h.get("cf-connecting-ip") ?? "";
  if (!/^[0-9a-fA-F:.]{2,45}$/.test(client)) return reply(502);

  const post = route.method === "POST";
  const authorization = post ? (h.get("authorization") ?? "") : "";
  if (post) {
    if (
      h.has("cookie") ||
      h.has("origin") ||
      !/^Bearer [A-Za-z0-9_-]{43}$/.test(authorization)
    )
      return reply(401);
    if (
      h.get("content-type") !== "application/json" ||
      h.has("content-encoding")
    )
      return reply(415);
    if (Number(h.get("content-length") ?? 0) > route.limit) return reply(413);
  }

  const [source, all] = post
    ? [env.SOURCE_WRITES, env.ALL_WRITES]
    : [env.SOURCE_READS, env.ALL_READS];
  // Source first, so a single noisy client cannot drain the shared budget.
  if (
    !(await source.limit({ key: network(client) })).success ||
    !(await all.limit({ key: "all" })).success
  )
    return reply(429, { "Retry-After": "10" });

  const body = await bounded(post ? request.body : null, route.limit);
  if (!body) return reply(413);
  const signed = await sign(await currentKey(env.DIP_INGRESS_KEY), {
    timestamp: String(Math.floor(Date.now() / 1000)),
    nonce: nonce(),
    host: env.PUBLIC_HOST,
    method: route.method,
    path: url.pathname,
    client,
    body,
    authorization,
  });
  const response = await env.GATEWAY.fetch(UPSTREAM + url.pathname, {
    method: route.method,
    headers: post
      ? {
          ...signed,
          Authorization: authorization,
          "Content-Type": "application/json",
        }
      : signed,
    body: post ? body : undefined,
    redirect: "manual",
    signal: AbortSignal.timeout(8000),
  });
  if (post || response.status !== 200) {
    await response.body?.cancel();
    return reply(PASS.has(response.status) ? response.status : 502);
  }
  const view = await bounded(response.body, VIEW_LIMIT);
  if (!view || response.headers.get("content-type") !== "application/json")
    return reply(502);
  return new Response(view, {
    headers: { ...SECURITY, "Content-Type": "application/json" },
  });
}

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch {
      // Tunnel, certificate, timeout or key fault. No detail leaves the edge.
      return reply(502);
    }
  },
} satisfies ExportedHandler<Env>;
