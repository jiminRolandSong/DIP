# 0024 · Serve the live view and the examples as one public site

Proposed on 2026-12-25. Implemented and tested locally. Not deployed.

## Context

The live view and the walkthrough were two pages at two addresses, and neither
mentioned the other. A visitor to the live view saw a small part of DIP.
[ADR 0019](0019-live-gateway.md) kept the static walkthrough off the live route.
That rule protected the gateway from carrying more than one bounded view.

## Decision

Serve one site from the Worker's static assets. The live view is the first page.
The incident, index, forecast, workspace, access, outage and benchmark pages
follow in the same navigation.

- **One bundle.** `web/demo.tsx` builds both the public site and the offline
  walkthrough. `worker/index.html` names the feed. `web/demo/index.html` does
  not, so the offline build has no live page and keeps `connect-src 'none'`.
- **Labels.** Every page except the live one states that it is a fixed example,
  a recorded lab run or a simulation.
- **No new route.** The Worker still accepts `/live.json` and the two agent
  routes. Assets are static, free of the request quota and never reach the
  gateway. The response headers and their policy are unchanged.
- **No real workspace.** Accounts, registration, tokens and the model-backed
  Copilot stay private. The workspace page is a simulation in browser memory.
  It accepts a label, sends nothing and shows no credential.

This replaces one sentence of ADR 0019, which kept the walkthrough off the public
route. Its other limits stand, including no tenant dashboards.

### Query ranking

`/live.json` gains `queries`: at most six entries with a local number, calls/s,
execution ms/s, mean ms and sampled lock waits over the last minute. The number
is assigned in the order the gateway meets a group and is lost on restart. SQL
text never reaches the gateway, and the group hash never leaves it. A gap, a
statistics reset, an eviction or a truncated list withholds the ranking. The
page accepts a gateway that does not send the field, so either side can be
deployed first.

The ranking shows how the time divides among query groups of one synthetic
database. That is acceptable here only because the schedule and the workload are
already public. Do not reuse the projection for a real database.

## Consequences

- The gateway image still embeds the plain page in `dip/live`. It is the
  fallback for the direct profile and is not public behind the Worker.
- The Worker build now needs the web dependencies.
- Publishing the site needs a Worker deployment. The ranking also needs a
  gateway deployment, which clears the live history. Each needs approval.
- Roll back by deploying the previous Worker version.
