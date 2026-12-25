# 0024 · Serve the live view and the examples as one public site

Proposed on 2026-12-25. The first version is deployed to staging. The live logs
below are implemented and tested locally.

## Context

The live view and the walkthrough were two pages at two addresses, and neither
mentioned the other. A visitor to the live view saw a small part of DIP.
[ADR 0019](0019-live-gateway.md) kept the static walkthrough off the live route.
That rule protected the gateway from carrying more than one bounded view.

## Decision

Serve one site from the Worker's static assets. The live view is the first page.
The other pages follow in the same navigation. Monitor holds Overview, Incidents
and Forecast. My databases holds Databases and Team access. Learn holds Index
lab, Benchmarks and Outage replay.

- **One bundle.** `web/demo.tsx` builds both the public site and the offline
  walkthrough. `worker/index.html` names the feed. `web/demo/index.html` does
  not, so the offline build has no live page and keeps `connect-src 'none'`.
- **Labels.** Every page states whether it shows live data, a fixed example, a
  recorded lab run or a simulation. Incidents, Forecast and Databases offer
  both a live version and their example.
- **No new route.** The Worker still accepts `/live.json` and the two agent
  routes. Assets are static, free of the request quota and never reach the
  gateway. The response headers and their policy are unchanged.
- **No real workspace.** Accounts, registration, tokens and the model-backed
  Copilot stay private. The Databases simulation runs in browser
  memory. It accepts a label, sends nothing and shows no credential.
- **Connection preview.** Connect your database shows the planned setup in five
  steps. It has no input fields, sends nothing and says that sign-up is not open.
  The account SQL repeats the reviewed restricted grants and never suggests
  `pg_read_all_stats`. The install command is marked as planned and carries a
  sample token. Real sign-up and the installer need their own decisions.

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

### Live logs

`/live.json` also gains three fields for the live versions of the example pages.
All stay in gateway memory and are lost on restart. A fourth field,
`details`, came later.

- `since`: seconds since the gateway accepted its first event.
- `incidents`: at most 20 joined findings from the last day. Each has the first
  and last detection, a rule code, the local query number, calls/s and mean ms
  before and during, and sampled lock waits.
- `outages`: at most ten heartbeat silences longer than a minute, with the
  number of samples that arrived late from the agent's queue.

- `details`: for up to eight of the newest incidents, the 24 intervals of the
  strongest window. Each has calls/s, execution ms/s and sampled lock waits of
  the one query group that the incident names. The gateway drops the oldest
  entries when they need more than 3500 bytes. The page draws the same charts
  and comparison as the worked example. Older incidents keep their summary.

The view stays under the Worker's 8192-byte limit. The forecast needs no new
field. It runs in the browser on the published points. The Databases walkthrough and
Team access stay simulations, because real ones need public accounts. Index lab and Benchmarks
stay recorded, because they report finished experiments.

Same limit as the ranking: do not reuse these projections for a real database.

## Consequences

- The gateway image still embeds the plain page in `dip/live`. It is the
  fallback for the direct profile and is not public behind the Worker.
- The Worker build now needs the web dependencies.
- Publishing the site needs a Worker deployment. The ranking also needs a
  gateway deployment, which clears the live history. Each needs approval.
- Roll back by deploying the previous Worker version.
