# DIP · Database Intelligence Platform

[![CI](https://github.com/jiminRolandSong/DIP/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/jiminRolandSong/DIP/actions/workflows/ci.yml)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%7C%2018-336791)
![MySQL](https://img.shields.io/badge/MySQL-8.4-00618a)
![Python](https://img.shields.io/badge/Python-3.12-3776ab)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue)](LICENSE)

**Did the database do more work, or did each call get slower?** DIP is an
agent-based observability platform for PostgreSQL and MySQL. It ranks query
groups by execution load, detects changes and links each finding to its
measurements without collecting raw SQL.

[DIP Cloud](https://dipcloud.dev/) · [Public demo](https://dip-ingress.dip-staging-741e6515.workers.dev/) · [Interactive walkthrough](https://jiminrolandsong.github.io/DIP/) · [Quick start](#quick-start) · [Documentation](#documentation)

## Explore DIP

| Where to start | What you can do |
| --- | --- |
| **DIP Cloud** | Explore an example chart in English or Korean. Private signup and Agent downloads are closed. |
| **Public demo** | Follow a dedicated synthetic PostgreSQL 18 database during a trial. The dashboard refreshes every 15 seconds while visible. |
| **Interactive walkthrough** | Replay a slowdown with fixed examples at any time, including between trials. No account or installation is required. |

**Reading a gap in the demo.** A fresh heartbeat confirms Agent contact.
Transaction rates and mean statement times can still be missing when clocks
diverge. A blank chart does not imply zero activity. See the
[clock investigation](docs/M29_17_CLOCK.md) for the evidence and rollout plan.

![DIP overview with transaction rate, statement time, sessions and lock waits on the same timeline](docs/screenshots/overview.png)

*The staging interface rendered locally with synthetic readings. The live site monitors a dedicated PostgreSQL 18 test database during bounded trials. Check freshness before interpreting a quiet chart.*

## Why DIP?

Two queries can both average **32 ms per call** and show very different
evidence. In the [incident walkthrough](https://jiminrolandsong.github.io/DIP/#incidents),
switch between **Lock contention** and **Slower calls**. Only one window
contains sampled lock waits. The other warrants a different next check.
A short wait can fall between samples.

- **Query diagnostics** compare call rate, weighted mean latency and execution time per second.
- **Incident investigation** connects a signal to its baseline, sample history, possible alternatives and next check.
- **PostgreSQL health** includes connections, transactions, cache, database size, long sessions and sampled blocking relationships in the private lab.
- **Delivery health** distinguishes fresh, delayed, missing and restricted observations.

## Product tour

Open any image at full size. All captures use synthetic inputs in a local browser.
The [complete gallery](docs/TOUR.md) includes data sources and regeneration steps.

| Investigate load | Explain a change |
| --- | --- |
| [![Query group ranking](docs/screenshots/queries.png)](docs/screenshots/queries.png) | [![Execution trend and finding](docs/screenshots/incidents.png)](docs/screenshots/incidents.png) |
| **Query performance** · Compare load and latency. | **Incident evidence** · Inspect a fixed six-minute case. |
| [![Forecast with a spike](docs/screenshots/forecast.png)](docs/screenshots/forecast.png) | [![Agent delivery status](docs/screenshots/agents.png)](docs/screenshots/agents.png) |
| **Forecast** · Explore a heuristic anomaly. | **Agent health** · Check the queue and last sample. |

[Onboarding](docs/TOUR.md#onboarding) · [Teams](docs/TOUR.md#teams) ·
[DBA Copilot](docs/TOUR.md#copilot) · [Index and benchmark labs](docs/TOUR.md#labs)

## System architecture

![Railway staging and the isolated PostgreSQL and MySQL labs](docs/diagrams/system.png)

[Full size](docs/diagrams/system.png) · [Mermaid source](docs/diagrams/system.mmd)

The Agent makes outbound requests. Database credentials stay at the observation
site. Every 15 seconds the staging Agent reads counters and buffers an
allowlisted sample in SQLite. A separate [scheduled Worker](docs/M29_8_CRON.md)
exports seven public gauges to Grafana. It has no database credentials.

[Follow ingestion, analysis and retry paths](docs/TELEMETRY.md) ·
[Architecture decisions](docs/adr/) · [Component reference](docs/ARCHITECTURE.md)

## Performance analytics and AI DBA Copilot

The diagnostic engine compares a complete minute with the previous five.
It checks continuity and counter validity before ranking query groups. A
gap, reset or visibility restriction can prevent a diagnosis. A sampled
wait supports a hypothesis about contention. It cannot establish causality.

The local **DBA Copilot** presents measured changes. An optional experimental
model orders evidence and deterministic rules provide fallback.
[Private weekly reports](docs/M29_BRIEFING.md) run on demand. External AI
review is disabled by default and requires owner consent for each request.
The public Advisor simulation never calls a provider.

## Security and privacy

Use dedicated read-only observers and verified TLS. Keep target secrets
outside Git and the browser. The public demo has no personal signup or
customer ingestion route. Private labs scope access by organization and
installation. Review the [security boundary](docs/SECURITY.md) and
[manual signed update procedure](docs/M24_UPDATES.md) before installation.

## Engineering results

These synthetic experiments answer different questions. They do not establish
a production SLA, general diagnostic accuracy or sustained capacity.

| Experiment | Observed result |
| --- | --- |
| [24-hour staging coverage](docs/experiments/M23_5_VERIFICATION.md#coverage) | **5,760 / 5,760** distinct 15-second slots in one aligned UTC window. The earlier [5,794 count](docs/experiments/M23_5_24H_REPORT.md) had no preserved cutoff. |
| [Receipt delay](docs/experiments/M23_5_VERIFICATION.md#coverage) | **2.182 s median**, **3.414 s p95**, 14.586 s maximum. Includes clock skew and timestamp rounding. |
| [Paired PostgreSQL benchmark](docs/M4_REPORT.md#r2-collection-cost) | **1.025% median throughput loss** across five pairs on a shared host. Collection p95 was 409.210 ms including analysis and persistence. |
| [Recovery rehearsal](PLANS.md#m22--original-remote-connectivity-plan) | After a failed first attempt, the repeat recovered all **5** queued events exactly once across 12 complete slots per site. Final delayed receipt came 63 s after scheduled reconnection. |
| [PostgreSQL and MySQL counters](docs/M21_BENCHMARKS.md) | Two 12-second pgbench phases completed 572,035 and 280,136 transactions. PostgreSQL counted 59 additional commits. Sysbench completed 30,728, matching the MySQL explicit commit delta in the selected mode. |
| [Diagnostic fixtures](docs/M18_VALIDATION.md) | **9/9** labelled windows matched and **10/10** invalid windows abstained. The raw local model preferred the expected evidence in 8/12 orderings. No demonstrated advantage over rules. |

## Quick start

Open the [hosted walkthrough](https://jiminrolandsong.github.io/DIP/) to try DIP without installing anything.

### Optional local walkthrough

For development and validation, use Node 24, npm and Python 3.12 from the repository root.

```sh
npm ci --prefix web
npm run demo --prefix web
python -m http.server 8080 --bind 127.0.0.1 --directory web/dist
```

Open [localhost:8080](http://127.0.0.1:8080/). No database, account or AI key is required.

### Installation and deployment

- **Operator lab** · Follow the [Docker Compose setup](docs/LAB_REFERENCE.md#run-locally-or-in-codex-cloud) for secrets, migration, health checks and shutdown.
- **Private Workspace** · On Linux or WSL2 with Docker and uv, review the [prerequisites](docs/M25_WORKSPACE.md), then run `uv sync --locked` and `./dip-workspace start`. Use only disposable synthetic data.
- **Agent** · [PostgreSQL preflight](docs/M24_LOCAL_PREFLIGHT.md) and [remote two-engine lab](docs/AGENT_INSTALL.md) cover credentials, permissions, buffering and rollback.
- **Staging** · Review the [release gates](docs/RELEASE.md) and [deployment rehearsals](docs/LAB_REFERENCE.md#where-to-go-next). A merge does not provision a private workspace.

## Development status and roadmap

**Public release status · January 1, 2027.** The [homepage](https://dipcloud.dev/)
is live. [PR #78](https://github.com/jiminRolandSong/DIP/pull/78) merged the
M29.17 clock warning and local rate checks. Demo rollout and recovery checks
are pending confirmation that the seven-day trial has ended. The change
keeps strict timing checks for incident analysis and private history.

**Private beta.** The [hosted Workspace](docs/M29_10_PRIVATE_CLOUD.md) is
separate from the public demo. Users will install an outbound Agent near
their database and keep database credentials there. The
[HTTPS rehearsal](docs/M29_15_HTTPS_LAB.md) covered first delivery and
recovery in an isolated lab. [Windows 11 acceptance](docs/M29_13_WINDOWS.md#m2916--first-owner-acceptance),
installer signing and hosted enrollment remain open.

See the [roadmap](docs/ROADMAP.md) and [execution plan](PLANS.md).

**Stack** · Python 3.12, FastAPI, PostgreSQL, MySQL 8.4, SQLite, React,
TypeScript, Playwright, Docker Compose, Railway, Cloudflare Workers,
Supabase and Grafana Cloud.

## Documentation
- [Private staging deployment rehearsal](docs/PRIVATE_DEPLOYMENT.md)

- [Private launch rehearsal and Windows handoff](docs/M29_18_19.md)

- [Cloud release checks](docs/DIPCLOUD.md) · [Desktop setup](docs/M29_11_DESKTOP.md) · [Beta readiness](docs/M29_12_BETA.md) · [Windows release checks](docs/M29_14_PRIVATE_BETA.md)
- [Windows validation](docs/M29_13_WINDOWS.md) · [Grafana for operators](https://orangehallway460.grafana.net/d/avv9lz?var-environment=staging&from=now-6h&to=now)
- [Product tour](docs/TOUR.md) · [Telemetry diagrams](docs/TELEMETRY.md) · [Runbook](docs/RUNBOOK.md)
- [Database health](docs/M26_HEALTH.md) · [Sessions and locks](docs/M27_SESSIONS.md) · [Incident replay](docs/M28_REPLAY.md)
- [Private workspace rehearsal](docs/M25_5_CLOUD.md) · [Public measurements](docs/M29_6_MEASURED.md) · [Feature tour](docs/M29_5_SHOWCASE.md)
- [Lab evidence and original setup commands](docs/LAB_REFERENCE.md) · [Test strategy](docs/TEST_STRATEGY.md) · [Monitoring](docs/M29_7_PLATFORM.md)

## License

DIP is open source under the [Apache License 2.0](LICENSE). Dependencies keep
their own licenses, listed in [third-party licenses](docs/THIRD_PARTY.md).
Unless you state otherwise, contributions you intentionally submit to DIP are
licensed under the same terms, as described in section 5 of the license.
