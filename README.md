# Database Intelligence Platform (DIP)

See [scheduled public staging gauges](docs/M29_8_CRON.md) for Grafana setup and local checks.

**Did the database do more work, or did each call get slower?**

DIP compares the last complete minute with the previous five. It ranks query
groups by execution load and links each finding to the samples behind it.
You can investigate a spike without collecting SQL text.

[**Watch the live demo**](https://dip-ingress.dip-staging-741e6515.workers.dev/) · [Offline walkthrough](https://jiminrolandsong.github.io/DIP/) · [Review M1–M5 evidence](#evidence-from-m1-to-m5) · [Run locally](#run-locally-or-in-codex-cloud)

[Try the M25 workspace on one PC](docs/M25_WORKSPACE.md) with a local PostgreSQL 18 shop, invitations and the M24 agent. Run `uv sync --locked` and `./dip-workspace start` from Linux or WSL2.

[M25.5 private workspace rehearsal](docs/M25_5_CLOUD.md) separates the PC shop and agent from account hosting. The hosted preview awaits deployment approval.

[M26 database health](docs/M26_HEALTH.md) adds PostgreSQL connection, transaction, cache, size, deadlock and temporary file history to the private workspace.

[M27 sessions and locks](docs/M27_SESSIONS.md) shows visible PostgreSQL activity, long transactions and sampled blocking relationships in the private workspace.

[M28 incident replay](docs/M28_REPLAY.md) connects the private notification center to transaction rates and blocking graphs around an incident.

[M29 weekly reports](docs/M29_BRIEFING.md) add private evidence guides and optional one-time external review. The updated public overview in this branch compares four charts on one timeline.

[Explore the M29.5 feature tour](docs/M29_5_SHOWCASE.md) from query load to lock evidence, simulated AI review and weekly reports. The updated bundle requires a separate publication step.

[DIP Platform Health](docs/M29_7_PLATFORM.md) documents the standalone staging exporter and its dry run.

[M29.6 measurement guide](docs/M29_6_MEASURED.md) covers synthetic health, sessions, blocking, replay and rolling coverage. Run `bash lab/check-managed.sh measured` in a disposable Docker lab.

## Watch it live

The [live view](https://dip-ingress.dip-staging-741e6515.workers.dev/) follows one private PostgreSQL 18
database. pgbench runs real transactions on synthetic data. A DIP agent sends
a sample every 15 seconds while the workload runs. The 40-minute schedule
includes a surge, slower calls and lock contention.

This is a staging trial. When the workload is paused, the page reports
old or missing samples. Incidents, Forecast and Databases also
read this feed. The other pages use recorded runs or simulations.

## Try the walkthrough

Two incidents show **32 ms per call**. Only one has sampled lock waits.
Open [PostgreSQL](https://jiminrolandsong.github.io/DIP/#incidents), switch
between the three cases and open **Evidence**. The orange band marks the
minute under investigation.

| Scenario | Calls/s | Mean time | What would you check next? |
|---|---:|---:|---|
| Lock contention | 2 | 32 ms | Compare the same group after the lock holder releases the row. |
| Slower calls | 2 | 32 ms | Check I/O and input distribution. Short waits can fall between polls. |
| Volume surge | 6 | 8 ms | Compare request counts and retries. Each call still takes 8 ms. |

The first two cases both consume 64 ms of execution time per second.
The sampled waits support a contention hypothesis. They cannot identify
a blocker. Select a metric and use the arrow keys to inspect each interval.

The [MySQL experiment](https://jiminrolandsong.github.io/DIP/#index),
[forecast](https://jiminrolandsong.github.io/DIP/#forecast) and
[access simulation](https://jiminrolandsong.github.io/DIP/#access) also
run in the browser. The walkthrough uses fixed examples, requires no
account and connects to no live database or hosted model.

The demo also includes two more investigations.

- [**Agents**](https://jiminrolandsong.github.io/DIP/#agents) simulates an outage. Step through reconnection to see why backfilled samples cannot resolve a signal alert.
- [**Benchmarks**](https://jiminrolandsong.github.io/DIP/#benchmarks) compares recorded pgbench and Sysbench totals with observer counters. [Read the experiment](docs/M21_BENCHMARKS.md) to see why 6,932 completed transactions can produce a zero delta.

To run the walkthrough locally, use `npm ci --prefix web && npm run demo --prefix web` with Node 24 and
serve `web/dist` using `python -m http.server 8080 --bind 127.0.0.1 --directory web/dist`.

## Evidence from M1 to M5

| Question | What the lab established | Inspect or reproduce |
|---|---|---|
| **M1** Can the observer change the target? | The lab checks write and DDL denial even with transaction read-only mode disabled. Restricted visibility stays explicit. | [Permission tests](tests/test_lab.py) · [Review](PLANS.md#m1-evidence-and-decision) |
| **M2** Can I trust the history? | Polls use 15-second slots. The later M4 run completed 200 of 200 enabled slots. A gap or reset invalidates the next rate. | [History tests](tests/test_history.py) · [Collection results](docs/M4_REPORT.md#r2-collection-cost) |
| **M3** Why did a group rank highly? | Rules compare weighted mean time and calls per second. A finding retains 25 observations spanning six minutes. Incomplete windows can yield no diagnosis. | [Rule tests](tests/test_analysis.py) · [Replay design](docs/adr/0004-analysis.md) |
| **M4** Can we reproduce the distinction? | All three paced runs per scenario matched the expected control, volume and lock outcomes. Five paired trials measured **1.025% median throughput loss** and **409.210 ms p95** collection time. | [Report and failed attempts](docs/M4_REPORT.md) · [Manifest](docs/m4-manifest.json) |
| **M5** Can I trace a finding back to its inputs? | The local dashboard keeps the selected UTC window fixed while health refreshes. Browser tests cover drill-down, stale results and restricted visibility. | [Browser tests](web/dashboard.spec.ts) · [Reproduce a lock incident](docs/RUNBOOK.md#investigate-locally) |

The M4 figures come from a synthetic PostgreSQL 18.7 workload on a shared
host. Scheduling noise affected individual trials. The demo uses illustrative
values. Neither set of numbers predicts production performance.

## Run locally or in Codex Cloud

From the repository root use Docker with Compose v2 and BuildKit, Bash, OpenSSL and Python 3.12. The first build downloads pinned images and locked packages. On Codex Cloud with a managed TLS proxy, first run `export COMPOSE_FILE=compose.yaml:compose.cloud.yaml` to mount the host CA bundle during builds. Use the default Compose file on a standard Docker host.

```sh
sh lab/secrets.sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Expect ready=true, both dependencies available and restricted cross-role visibility. GET /api/v1/live tests the process alone. GET /api/v1/connectivity repeats the database checks. See /api/v1/openapi.json for schemas. Only the API publishes a loopback port. Set DIP_PORT to change the host port.

The one-shot migrator runs before API startup. Keep .secrets private and together with the corresponding volumes. Generation preserves existing passwords. Compose uses container UID 0 to read host-only secret mounts. The standalone Railway image defaults to UID 10001. Run `docker compose down` to stop and retain data. Only for disposable lab resets, `docker compose down -v` permanently deletes both database volumes.

## Where to go next

- [Static release checks](docs/RELEASE.md) cover packaging and the outstanding live launch gates.
- [Lab guide](docs/RUNBOOK.md) covers setup, dashboards, history APIs, migrations and cleanup.
- [Query performance and Copilot](docs/RUNBOOK.md#m18--query-performance-and-dba-copilot) explains the workspace. [Validation results](docs/M18_VALIDATION.md) separate rule decisions from model ordering.
- [Agent installation](docs/AGENT_INSTALL.md) covers remote TLS, buffering, upgrade and rollback. [Staging plan in Korean](docs/M19_REMOTE_KO.md) lists the remaining network tests.
- [Private staging rehearsal](docs/M23_STAGING_KO.md) runs the two agents through a TLS gateway with `bash lab/check-staging.sh`.
- [Single-site preflight](docs/M23_STAGING_KO.md#m232-현장별-사전-점검) checks one disposable target with `bash lab/check-site.sh postgresql` or `bash lab/check-site.sh mysql`. No receiver required.
- [Optional Supabase storage rehearsal](docs/M23_SUPABASE_KO.md) uses disposable local PostgreSQL with `uv sync --locked` and `bash lab/check-managed.sh`.
- [Private staging receiver](docs/M23_RECEIVER_KO.md) previews the upload with `python -m deploy.receiver`. No Railway credentials required.
- [Live synthetic gateway rehearsal](docs/M23_GATEWAY_KO.md) checks the separate demo with `python -m deploy.receiver --preview-gateway`.
- [Cloudflare ingress rehearsal](docs/M23_CLOUDFLARE_KO.md) tests a signed Worker-to-gateway path with `npm ci --prefix web && npm ci --prefix worker && npm test --prefix worker`. Requires Node 22.19 or later. The live view uses this path.
- [Hosted agent and real workload](docs/M23_HOSTED_AGENT_KO.md) previews three private services with `python -m deploy.hosted`. The [workload guide](docs/M23_WORKLOAD_KO.md) and [cost model](docs/M23_COST_MODEL.md) cover limits and spending. Off by default. A bounded staging trial uses them.
- [Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md) · [Tests](docs/TEST_STRATEGY.md) · [Roadmap](docs/ROADMAP.md) · [Execution record](PLANS.md)

## Standard workloads

[Run pgbench, a public Iris dataset query and Sysbench](docs/M21_BENCHMARKS.md)
against disposable targets. The lab produces an offline HTML report and
aggregate JSON. These short runs verify the agent counters under load.

[Two-site agent recovery rehearsal and independent network checklist](docs/M22_NETWORK_KO.md) · Synthetic lab only.

Run the optional synthetic retention regression on a Docker host with
the managed lab prerequisites using `PG_MAJOR=16 DIP_RETENTION_TEST=1 bash lab/check-managed.sh`
and repeat with `PG_MAJOR=18`. See [the release gate](docs/adr/0023-demo-retention.md).

### Staging release preview

The manual Staging release preview workflow requires current main and a
successful push CI run for that SHA. It stages the receiver, gateway and
ingress offline. No provider secrets, workload, publish or migration step.
Before any future release verify Railway source triggers including dip-setup,
require environment approval, pin the approved SHA and rollback image,
and check readiness and a read-only feed after each service. Stop on drift.
See [retention constraints](docs/adr/0025-demo-counter-pairs.md).

### Local PostgreSQL agent preview

[Install a private profile and check the target](docs/M24_LOCAL_PREFLIGHT.md)
with `./dip-agent install`, `doctor`, `status` and explicit `run`.
Synthetic use only. See [ADR 0026](docs/adr/0026-local-agent-cli.md).

### Signed update and recovery drill

Use the [offline release guide](docs/M24_UPDATES.md) for local version
checks, pinning, manual verification, activation and rollback. Run
`.venv/bin/pytest -q lab/trial/test_agent_release.py` and
`PG_MAJOR=16 bash lab/check-preflight.sh`, then repeat with PG_MAJOR=18.
