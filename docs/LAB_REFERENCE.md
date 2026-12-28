# Lab evidence and installation reference

| Question | What the lab established | Inspect or reproduce |
|---|---|---|
| **M1** Can the observer change the target? | The lab checks write and DDL denial even with transaction read-only mode disabled. Restricted visibility stays explicit. | [Permission tests](../tests/test_lab.py) · [Review](../PLANS.md#m1-evidence-and-decision) |
| **M2** Can I trust the history? | Polls use 15-second slots. The later M4 run completed 200 of 200 enabled slots. A gap or reset invalidates the next rate. | [History tests](../tests/test_history.py) · [Collection results](M4_REPORT.md#r2-collection-cost) |
| **M3** Why did a group rank highly? | Rules compare weighted mean time and calls per second. A finding retains 25 observations spanning six minutes. Incomplete windows can yield no diagnosis. | [Rule tests](../tests/test_analysis.py) · [Replay design](adr/0004-analysis.md) |
| **M4** Can we reproduce the distinction? | All three paced runs per scenario matched the expected control, volume and lock outcomes. Five paired trials measured **1.025% median throughput loss** and **409.210 ms p95** collection time. | [Report and failed attempts](M4_REPORT.md) · [Manifest](m4-manifest.json) |
| **M5** Can I trace a finding back to its inputs? | The local dashboard keeps the selected UTC window fixed while health refreshes. Browser tests cover drill-down, stale results and restricted visibility. | [Browser tests](../web/dashboard.spec.ts) · [Reproduce a lock incident](RUNBOOK.md#investigate-locally) |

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

- [Static release checks](RELEASE.md) cover packaging and the outstanding live launch gates.
- [Lab guide](RUNBOOK.md) covers setup, dashboards, history APIs, migrations and cleanup.
- [Query performance and Copilot](RUNBOOK.md#m18--query-performance-and-dba-copilot) explains the workspace. [Validation results](M18_VALIDATION.md) separate rule decisions from model ordering.
- [Agent installation](AGENT_INSTALL.md) covers remote TLS, buffering, upgrade and rollback. [Staging plan in Korean](M19_REMOTE_KO.md) lists the remaining network tests.
- [Private staging rehearsal](M23_STAGING_KO.md) runs the two agents through a TLS gateway with `bash lab/check-staging.sh`.
- [Single-site preflight](M23_STAGING_KO.md#m232-현장별-사전-점검) checks one disposable target with `bash lab/check-site.sh postgresql` or `bash lab/check-site.sh mysql`. No receiver required.
- [Optional Supabase storage rehearsal](M23_SUPABASE_KO.md) uses disposable local PostgreSQL with `uv sync --locked` and `bash lab/check-managed.sh`.
- [Private staging receiver](M23_RECEIVER_KO.md) previews the upload with `python -m deploy.receiver`. No Railway credentials required.
- [Live synthetic gateway rehearsal](M23_GATEWAY_KO.md) checks the separate demo with `python -m deploy.receiver --preview-gateway`.
- [Cloudflare ingress rehearsal](M23_CLOUDFLARE_KO.md) tests a signed Worker-to-gateway path with `npm ci --prefix web && npm ci --prefix worker && npm test --prefix worker`. Requires Node 22.19 or later. The live view uses this path.
- [Hosted agent and real workload](M23_HOSTED_AGENT_KO.md) previews three private services with `python -m deploy.hosted`. The [workload guide](M23_WORKLOAD_KO.md) and [cost model](M23_COST_MODEL.md) cover limits and spending. Off by default. A bounded staging trial uses them.
- [Architecture](ARCHITECTURE.md) · [Security](SECURITY.md) · [Tests](TEST_STRATEGY.md) · [Roadmap](ROADMAP.md) · [Execution record](../PLANS.md)

## Standard workloads

[Run pgbench, a public Iris dataset query and Sysbench](M21_BENCHMARKS.md)
against disposable targets. The lab produces an offline HTML report and
aggregate JSON. These short runs verify the agent counters under load.

[Two-site agent recovery rehearsal and independent network checklist](M22_NETWORK_KO.md) · Synthetic lab only.

Run the optional synthetic retention regression on a Docker host with
the managed lab prerequisites using `PG_MAJOR=16 DIP_RETENTION_TEST=1 bash lab/check-managed.sh`
and repeat with `PG_MAJOR=18`. See [the release gate](adr/0023-demo-retention.md).

### Staging release preview

The manual Staging release preview workflow requires current main and a
successful push CI run for that SHA. It stages the receiver, gateway and
ingress offline. No provider secrets, workload, publish or migration step.
Before any future release verify Railway source triggers including dip-setup,
require environment approval, pin the approved SHA and rollback image,
and check readiness and a read-only feed after each service. Stop on drift.
See [retention constraints](adr/0025-demo-counter-pairs.md).

### Local PostgreSQL agent preview

[Install a private profile and check the target](M24_LOCAL_PREFLIGHT.md)
with `./dip-agent install`, `doctor`, `status` and explicit `run`.
Synthetic use only. See [ADR 0026](adr/0026-local-agent-cli.md).

### Signed update and recovery drill

Use the [offline release guide](M24_UPDATES.md) for local version
checks, pinning, manual verification, activation and rollback. Run
`.venv/bin/pytest -q lab/trial/test_agent_release.py` and
`PG_MAJOR=16 bash lab/check-preflight.sh`, then repeat with PG_MAJOR=18.
