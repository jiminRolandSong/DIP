// Lab stand-in for the public Cloudflare edge: TLS in front of the built Worker.
import { readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:https";
import { tunnel, worker } from "./harness.mjs";

const { TARGET, INGRESS_KEY, EDGE_DIR, EDGE_BIND } = process.env;
const edge = await worker(tunnel(7000, [], TARGET), INGRESS_KEY);
const counts = {};
const server = createServer(
  {
    key: readFileSync(EDGE_DIR + "/edge.key"),
    cert: readFileSync(EDGE_DIR + "/edge.crt"),
  },
  async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    counts[request.url] = (counts[request.url] ?? 0) + 1;
    writeFileSync(EDGE_DIR + "/requests.json", JSON.stringify(counts));
    // A provider page: no marker header, and a status that means revocation.
    if (process.env.EDGE_FAULT) return response.writeHead(403).end();
    const { host, connection, ...headers } = request.headers;
    const answer = await edge.fetch(request.url, {
      method: request.method,
      headers,
      body: request.method === "POST" ? Buffer.concat(chunks) : undefined,
    });
    const body = Buffer.from(await answer.arrayBuffer());
    response.writeHead(answer.status, Object.fromEntries(answer.headers));
    response.end(body);
  },
);
server.listen(Number(process.env.EDGE_PORT ?? 0), EDGE_BIND, () =>
  writeFileSync(EDGE_DIR + "/port", String(server.address().port)),
);
process.on("SIGTERM", async () => {
  server.closeAllConnections();
  server.close();
  await edge.stop();
});
