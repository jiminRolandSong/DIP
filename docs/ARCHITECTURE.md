# System architecture

[ADR 0048](adr/0048-ordinary-databases.md) · Analyze statements of every login except the observer, accept the default TEMP grant and explain missing statistics.

[ADR 0044](adr/0044-private-assignment.md) · Require reviewed store and release assignments for the private hostname.

[ADR 0043](adr/0043-demo-clock.md) · Only the public synthetic projection can recover local rates during clock divergence. Preserve strict private checks. [ADR 0049](adr/0049-steady-clock-offset.md) lets its incident rules run under a steady offset.

[ADR 0042](adr/0042-dipcloud-origins.md) · Keep the static homepage isolated. Only app.dipcloud.dev may serve as a Workspace host within the zone.

[M29.15 desktop HTTPS rehearsal](M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.12](M29_12_BETA.md) · See [ADR 0040](adr/0040-private-beta-readiness.md) for the private entry point and local checks.

[ADR 0039](adr/0039-desktop-locations.md) selects the Agent runtime by database location. The same v2 payloads, queue and private receiver serve both operating systems.

[Cloud-first private beta](M29_10_PRIVATE_CLOUD.md) uses a PC Agent, dedicated HTTPS Workspace, private Receiver and isolated managed tenant store. The public demo and local lab remain separate.

[Guided local onboarding](M29_9_ONBOARDING.md) reuses the private Workspace, observer preflight, signed release launcher and current installation inventory.

The [scheduled Worker](M29_8_CRON.md) reads the same public feed and publishes a subset of the platform gauges.

The [platform exporter](M29_7_PLATFORM.md) runs independently of the Agent, Gateway and Receiver. It has no inbound interface or target credentials.

The [optional public projection](M29_6_MEASURED.md) computes health, session and incident evidence after Receiver acceptance. Four in-memory bitsets track rolling coverage without a public database reader.

[ADR 0001](adr/0001-initial-architecture.md) defines the modular monolith. [ADR 0002](adr/0002-cloud.md) selects continuous private Railway hosting independent of the developer laptop. Codex Cloud and GitHub support development and review. Docker Compose isolates local tests. See the [deployment plan](DEPLOYMENT.md).

## Components

The code on main covers milestones through M23.4 and the M23.5 staging work. The operator app and the workspace are independent applications with separate storage schemas, logins and migration branches.

| Component | Entry point | Role | Where it has run |
|---|---|---|---|
| Operator app | dip.main | Collector, analysis, API and dashboard for one PostgreSQL target. DIP_V2 adds a local MySQL application at /mysql/. | Local labs. Hosted use follows the [deployment gates](DEPLOYMENT.md). |
| Workspace | dip.tenants | Organization accounts, installations, alerts and query analysis | Local lab only |
| Agent | dip.agent, dip.remote | Reads PostgreSQL or MySQL and sends typed counters outbound from a SQLite queue | Local labs |
| Receiver | dip.receiver, dip.staging | Accepts authenticated v2 agent traffic and writes to the tenancy store | Local rehearsal |
| Direct gateway | dip.gateway | Forwards one synthetic installation and serves a bounded live view | Local rehearsal, launch blocked by ADR 0020 |
| Cloudflare ingress | worker/, dip.ingress | Signs requests at a Worker and verifies them at a loopback gateway | Staging trial |
| Public site | web/demo.tsx, worker/index.html | Live view and labelled examples in one static bundle ([ADR 0024](adr/0024-one-public-site.md)) | Staging trial |
| Offline walkthrough | web/demo.tsx, web/demo/index.html | The same bundle without a feed or a connection | GitHub Pages |

![Agent delivery paths to the tenancy store](diagrams/components.png)

[Full size](diagrams/components.png) · [Mermaid source](diagrams/components.mmd)

The sections up to M13 describe the operator app. Later sections cover the workspace and the agent path.

## Operator app

The lab runs separately because it needs write access.

![Operator application, collector and isolated lab runner](diagrams/operator.png)

[Full size](diagrams/operator.png) · [Mermaid source](diagrams/operator.mmd)

[ADR 0003](adr/0003-postgresql18.md) extends the adapter and isolated lab to PostgreSQL 18.

## Stack evaluation

| Choice | Decision and trade-off |
|---|---|
| Python, FastAPI, Pytest | Adopt for typed HTTP contracts, OpenAPI and fixture-driven analysis. Use synchronous database calls in a dedicated collector thread and synchronous request handlers with a bounded pool. Avoid blocking the HTTP event loop. |
| SQLAlchemy Core, psycopg 3, Alembic | Core and migrations for repository constraints and explicit analytical SQL. Use psycopg for fixed PostgreSQL probes. Two access paths keep vendor statistics separate from persistence. |
| PostgreSQL repository | Separate instance for isolation, joins and transactional writes. Costs memory compared with SQLite. Measure growth before adding extensions or partitions. |
| React and TypeScript | Added at M5 for linked selections and charts. Build static assets once, serve through FastAPI. A second toolchain is justified only once the API stabilizes. |
| Compose, GitHub Actions | Compose for pinned local services and disposable tests. GitHub Actions runs the synthetic tests. Keep timing benchmarks off shared runners. |
| Prometheus, Grafana, OpenTelemetry | M7 adds [local collector monitoring](adr/0006-monitoring.md) with Prometheus and Grafana. Defer tracing until timing attribution needs it. Keep query storage in the repository. |

## Collection and failure boundaries

![Read, persist and analyze a sample under writer ownership](diagrams/collection.png)

[Full size](diagrams/collection.png) · [Mermaid source](diagrams/collection.mmd)

- Run one server worker with one lifespan-managed scheduler. Hold a session advisory lock in the repository on a dedicated connection. A second instance stays passive. On connection loss stop scheduling until ownership is reacquired. Unique slot keys handle ambiguous commits.
- Schedule on a monotonic clock every 15 s. Skip missed slots, never queue catch-up polls. Bound connection and statement times to 2 s each, cancel a cycle at 10 s. Retry target errors on subsequent ticks with capped exponential backoff up to 60 s. Reprobe on reconnect or capability error.
- If storage fails, expose degraded readiness and a process-local failure count. Discard uncommitted samples, infer gaps on recovery and retry pending analysis in slot order. The operator app has no durable queue. See [storage](DATA_MODEL.md).
- Collect database transaction counters from pg_stat_database for the configured database. From pg_stat_activity count visible active sessions and active Lock waits, excluding the observer backend. Group by visible query identity when possible. Never infer a blocker from a wait alone.
- Optionally read pg_stat_statements counters for completed top-level statements in the configured workload role and database. Use pg_stat_statements(false) to omit text. Read reset and eviction markers before and after. Use separate short read-only transactions for optional probes so failure preserves core metrics. Order by cumulative execution time, take 101 rows to detect truncation, retain 100. This favors historic heavy queries. Label rankings as tracked coverage and suppress global conclusions on truncation. The limit bounds output, not source scan cost.
- Statistics are approximate across probes. Capture collection span, target clock and restart time. Flag clock differences over 5 s and suppress time correlation while skewed. Use collector UTC for display and monotonic elapsed time within one process epoch for rates.

PostgreSQL references for [statistics visibility and snapshots](https://www.postgresql.org/docs/16/monitoring-stats.html) and [statement identities, counters and deallocation](https://www.postgresql.org/docs/16/pgstatstatements.html).

## Adapter boundary

The application factory injects a typed adapter, defaulting to PostgreSQL. The PostgreSQL and MySQL adapters both implement probe, collect and close.

| Operation | Output |
|---|---|
| probe() | Engine version, source identity, visibility scope and supported metric families with reason codes |
| collect(deadline, capabilities) | Immutable snapshot envelope with typed counters, gauges, opaque group IDs, reset markers, timestamps and per-family quality |
| close() | Release connections even after cancellation |

Translate driver failures into timeout, denied, unsupported or unavailable. Never return driver objects or SQL to the core. Capabilities include transactions, activity, statement totals and wait attribution independently. An engine lacking query IDs may supply database gauges alone. Only compare metrics with matching semantics and units. A fake adapter exercises that path in tests.

## Diagnostic method

For each group compare a completed 60 s window with the immediately preceding 300 s. Use four and twenty consecutive valid 15 s intervals respectively at default cadence. Require full coverage, at least 20 calls in each window and positive baseline mean and rate. Apply [delta rules](DATA_MODEL.md) first. Evaluate once per minute aligned to UTC. Initial thresholds are hypotheses.

1. Rank groups by total execution milliseconds. For contribution to change, subtract baseline milliseconds per second from current milliseconds per second. Show negative changes too.
2. Flag slowdown when weighted mean doubles and rises by at least 10 ms. Flag volume growth when call rate doubles and mean stays within 20% of baseline. Rule version 2 also requires a doubling against the baseline rate after excluding leading zero-call intervals, with at least one minute remaining. Keep subsequent pauses and report full-window ratios. Both rate and mean can grow. Report both ratios and avoid a volume-only label in that case.
3. Add **possible lock contention** only to a slowdown with matching database, role and query ID observed actively waiting on Lock in at least two distinct current samples. Require unambiguous top-level mapping in the controlled workload. Otherwise present database waits separately. Sampled waits can miss short events or reflect unrelated work.
4. Include rule version, windows, input IDs, values, thresholds, evidence limits, alternative causes and next check. For contention suggest repeating without the holder and comparing the same group. For unexplained slowdown consider data distribution or I/O. No automatic action. Return insufficient evidence with reasons separately from a valid window with no rule matched.

Example with equal call rates of 2/s and means of 8 and 32 ms gives +48 execution ms/s. Two matching wait samples support contention. Zero observed waits leaves the slowdown unexplained.

## HTTP contract

Same-origin JSON under /api/v1. One configured target. All routes GET only. Return UTC RFC 3339 times, unit-bearing field names, opaque IDs and explicit null reasons. Publish OpenAPI at /api/v1/openapi.json and check the TypeScript client against it in CI.

| Path | Contract |
|---|---|
| /live | Process liveness without database access |
| /ready | Readiness flag only, for the hosting health check |
| /connectivity | Same live checks as M1 health, including repository schema access |
| /health | M1 readiness, sanitized target and repository status, request ID and capabilities. 503 on unavailable core transaction statistics, repository or capacity. Restricted optional families preserve readiness. M2 reports per-family freshness and lag, and rejects stale core data. |
| /metrics?from=…&to=… | Ordered database rates, activity and wait gauges with quality and gaps |
| /queries?from=…&to=… | Ranked group IDs, calls, execution_ms, mean_ms, calls_per_s, coverage and prior-window comparison where available |
| /queries/{id}?from=…&to=… | Group timeline and sampled waits |
| /findings?from=…&to=… | Findings by evaluation time, assessment status and abstention reasons |
| /findings/{id} | Rule, current and baseline summaries, linked sample IDs, alternatives and next check |

Time filters use (from, to] on interval ends, default last hour, maximum 24 h. Compare with the preceding five minutes for query summaries. Findings retain their original windows. Page lists with opaque cursor and limit 50, maximum 100, stable ID tie-break and fixed upper cutoff. Use 422 for invalid inputs, 404 for unknown or expired detail, 503 for storage failure. Error body carries code and request_id. Empty valid ranges return 200 with coverage metadata.

Dashboard opens on freshness and database trends. Selecting a window refreshes rankings and findings together. Selecting a group opens its timeline. Finding detail pins the original windows and shows arithmetic and missing evidence. Display stale and denied states even when older data exists.

## Optional intelligence

Under [ADR 0005](adr/0005-explanations.md), the M6 browser explainer accepts only a bounded finding summary and permitted evidence IDs. Validate returned references and numeric claims against that summary. On timeout, unsupported claims or unavailable model show the deterministic explanation. No database tools, model-driven ranking or outbound transmission by default.

[ADR 0004](adr/0004-analysis.md) defines M3 recovery and evidence. Query and finding routes use one repeatable-read snapshot per request. Pagination fixes the upper time bound and orders by execution time then group UUID, or newest assessment then UUID. Recovered assessments can appear between requests.

## M5 local dashboard

The local Docker build bundles React and TypeScript with esbuild. FastAPI serves
three exact same-origin files. Node is build-only. CI regenerates types against
the running OpenAPI document. No new runtime service, database grants,
migration or cloud routes are required.

Live health is independent of the frozen historical selection. The client
rounds the latest window down to a 15-second slot after a five-second grace
period. A lab link may pin the one-minute view with an end epoch in seconds.
Use a synchronized client clock. Requests share explicit UTC bounds and
follow server cursors alone, up to four pages per resource. Changing windows
aborts old reads. Separate requests can see different recovery commits.
Finding evidence always uses the stored original windows.

## M8–M12 local workspace

[ADR 0007](adr/0007-local-multi-engine.md) defines the opt-in topology.
The authenticated PostgreSQL application at / and MySQL application at /mysql/
each expose their own api/v1 namespace, including health, metrics, queries,
findings and copilot. The MySQL namespace alone exposes plan. Use each
namespace's openapi.json for its contract. Both readers resolve the target
from server configuration before selecting telemetry. Existing PostgreSQL
storage, roles and migrations stay unchanged. Session-local benchmark tables
disappear on close. The latest sanitized comparison replaces the prior one.
The optional model has no database network, host port or credentials.

## M13 hosted PostgreSQL workspace

[ADR 0008](adr/0008-private-dashboard.md) adds an authenticated, opt-in web
surface to the same process. The app refreshes recent history every 15 seconds
while visible and pauses for inspection. Collector lifetime is independent of
browser sessions. The static demo never points to the hosted API. A separate
migration command shares one transaction and the primary collector lock.

## Workspace identity lab

[ADR 0009](adr/0009-workspaces.md) introduces the independent
`dip.tenants:create_app` factory. Browser HTTPS requests reach an account
gate, then the PostgreSQL identity adapter over verified TLS. The session
determines the profile returned by `GET /api/v1/me` and the organization
visible through `GET /api/v1/installations/latest`. No legacy targets
or collector routes are mounted.

## Outbound sampling

[ADR 0010](adr/0010-agent.md) adds a separate local process. The agent
reads synthetic PostgreSQL through the existing observer adapter. Every
15 seconds it projects an allowlist of three integers and posts them over
HTTPS to the workspace. No target connection originates at the workspace.
The server derives installation scope from the bearer credential and
stores the sample in one database transaction. The HTML workspace shows
the latest totals on page load and marks slots older than 45 seconds stale.

## M16 installation management

The workspace renders an owner inventory and accepts form POSTs at
`/installations`. The session digest scopes both inventory and management
inside PostgreSQL. The agent continues to use the separate bearer endpoint.
The owner sees waiting, recent or stale status based on the latest sample
for the current token when the page loads. Refresh to update the snapshot.
See [ADR 0011](adr/0011-enrollment.md).

## M17 workspace

[ADR 0012](adr/0012-alerts.md) implements the first gates of the
[gap analysis](M17_GAP_ANALYSIS_KO.md) in the loopback workspace. In v2,
the agent runs independent sampling, heartbeat and flush loops. A local
SQLite file queues allowlisted samples. The FastAPI lifespan evaluates
policies and delivers in-app notices every 15 seconds independently of
browser activity. The existing operator app, local multi-engine stack
and public walkthrough do not mount these routes.

The [engine binding](adr/0013-agent-engines.md) applies to v1 and v2.
MySQL 8.4 reuses the lab adapter with an explicit localhost connection.

## M18 · Workspace analysis

The outbound agent projects adapter snapshots into optional v2 query
groups before spooling. The workspace reads the current revision through
tenancy.series, converts a six-minute slice to DIP Frames, and runs the
same assessment rules used by the operator app. The dashboard and JSON
read the same report. See [ADR 0014](adr/0014-query-analysis.md).

## M19 · Remote ingestion

Agent → direct TLS receiver → tenancy.remote_push → existing v2 stream.
The owner workspace stays private. See [ADR 0015](adr/0015-remote.md)
and the [installation guide](AGENT_INSTALL.md).

## M23.1 · Staging rehearsal

[ADR 0016](adr/0016-staging-gateway.md) adds a private gateway profile
in front of the same receiver. Each hop verifies its own TLS peer.
The original direct path and the hosted operator service stay separate.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

The receiver and local Workspace can use an isolated postgres database through verified TLS. [ADR 0017](adr/0017-managed-store.md) keeps agent and operator paths separate.

## M23.2 F · [Private receiver](M23_RECEIVER_KO.md)

Use a single private dual-stack TLS worker behind a separately approved gateway. See [ADR 0018](adr/0018-private-receiver.md).

## M23.2 · [Synthetic live gateway](M23_GATEWAY_KO.md)

Use a separate stateless gateway and a memory-only synthetic activity view. See [ADR 0019](adr/0019-live-gateway.md).

## M23.2 · Gateway peer verification

ADR 0020 requires exclusive socket peers and per-source quotas. CI checks isolated peer rejection and container logs. Provider evidence remains mandatory before launch.

## M23.3 · [Cloudflare ingress](M23_CLOUDFLARE_KO.md)

Client → HTTPS → Worker → Workers VPC → tunnel → loopback gateway → verified
HTTPS → private receiver → verified TLS → PostgreSQL. One gateway handler
serves two trust boundaries. Direct keeps the ADR 0020 socket peer checks.
Signed accepts only Worker signatures on 127.0.0.1. Each profile has its own
image, service name and configuration, and neither can start as the other.
The Worker serves the page from static assets. Only /live.json and the two
agent routes cross the tunnel. See [ADR 0021](adr/0021-cloudflare-ingress.md).

## M23.4 · [Hosted agent and workload](M23_HOSTED_AGENT_KO.md)

Three private services join the staging profile: a disposable PostgreSQL target,
a bounded pgbench generator and the existing remote agent under dip.hosted.
Each holds its own credential only. The agent leaves through the Worker, so the
path from M23.3 is unchanged. The generator and the ingress share one pure
calendar, dip/schedule.py. The ingress derives rates and rule signals from
accepted samples with the same history and analysis code as the workspace.
See [ADR 0022](adr/0022-hosted-agent-workload.md).

[ADR 0028](adr/0028-personal-workspace.md) adds an opt-in local overlay after t007 for workspace onboarding. The hosted receiver and original lab retain their existing schema.

## M25.5 · Private workspace

[ADR 0029](adr/0029-private-workspace.md) reuses M25 sessions, the v2 contract and the private receiver on an isolated network. The shop has a separate launcher.

## M26 · Database health

[ADR 0030](adr/0030-database-health.md) adds optional counters to existing observations. The adapter reads aggregates. Workspace analysis computes rates and the HTML view renders hourly charts.

## M27 · Session evidence

[ADR 0031](adr/0031-session-evidence.md) keeps lock lookups inside the PostgreSQL adapter. The Agent passes bounded numeric evidence through v2. The workspace ranks direct blocking relationships within a single sample.

## M28 · Incident replay

[ADR 0032](adr/0032-private-replay.md) reuses the incident journal, per-transition uniqueness and bounded series. The optional personal evaluator checks three recent slots per eligible stream.

## M29 · Weekly reports and evidence review

[ADR 0033](adr/0033-consented-review.md) introduces an optional private provider adapter and revision-scoped weekly SQL aggregate. The public view continues to use the ADR 0024 feed.

[ADR 0045](adr/0045-light-demo.md) limits synthetic light reads and distinguishes verified quiet intervals from missing measurements.
