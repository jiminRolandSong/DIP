# Database Intelligence Platform (DIP)

[**Try the interactive demo →**](https://jiminrolandsong.github.io/DIP/) · [How explanations work](#evidence-backed-explanations) · [Dual-engine lab](#dual-engine-workspace) · [Local setup](#run-locally-or-in-codex-cloud)

**Why did database execution time rise?** Compare three synthetic incidents in
your browser. Switch between **Lock contention** and **Slower calls**. Both
show 32 ms per call, but only one has sampled waits. Choose **Volume surge**
to see how more calls can increase total work while each call stays at 8 ms.
Choose a metric card to plot its 15-second samples. Hover, tap, or focus
the chart and use the arrow keys to inspect a time. The orange band marks
the current minute. Open **Evidence** to trace the explanation to its
samples. Use the sun or moon control to switch themes.

### Explore DIP 2.0

| Interactive view | Try this |
|---|---|
| [PostgreSQL](https://jiminrolandsong.github.io/DIP/#incidents) | Compare lock contention with slower calls, then open the rule preview and inspect its evidence. |
| [MySQL](https://jiminrolandsong.github.io/DIP/#index) | Switch from a full scan to an indexed lookup. Compare estimated rows with measured median timings in two synthetic lab runs. |
| [Forecast](https://jiminrolandsong.github.io/DIP/#forecast) | Toggle a spike or a missing observation to see how the 15-second projection responds. |
| [Access](https://jiminrolandsong.github.io/DIP/#access) | Restrict a simulated account to one engine, then revoke it. |

The public walkthrough uses fixed examples and needs no account or API key.
Access responses and the Copilot rule preview are illustrative. No hosted model runs here.
The full dashboard runs locally. Railway and the database services stay private.

## Evidence-backed explanations

Open a finding in the dashboard to see its rule summary, original time windows,
comparison and sample references. **Explain with local AI** optionally asks an
already available browser LanguageModel to choose between two checked phrasings
(absolute values or a ratio). It cannot change the diagnosis. Unsupported
browsers, offline models, replies with changed numbers or references and a
five-second timeout leave the default wording in place. Incomplete evidence
disables explanation. See [ADR 0005](docs/adr/0005-explanations.md).

To build the public example separately, use Node 24 and run
`npm ci --prefix web`, `npm run demo --prefix web`, then
`python3 -m http.server 3000 --bind 127.0.0.1 --directory web/dist`.
Open http://127.0.0.1:3000/. Only the static demo files belong on GitHub Pages.

## Platform

DIP samples a synthetic PostgreSQL 16 or 18 target every 15 seconds. A separate telemetry database retains seven days of history. The API distinguishes measured zero, restricted visibility, collection failures and missing intervals. Versioned findings link to their input observations. The local React dashboard links these views at http://127.0.0.1:8000/.

## Dual-engine workspace

Use a new shell and a separate project for this loopback-only M8–M12 lab.
The public demo stays independent. Start with Docker Compose v2, OpenSSL,
Python 3.12 and uv in the repository root. In Codex Cloud insert
`compose.cloud.yaml:` immediately before `compose.v2.yaml` in COMPOSE_FILE.

```sh
export COMPOSE_PROJECT_NAME=dip-v2 DIP_PORT=8012
export COMPOSE_FILE=compose.yaml:compose.v2.yaml
sh lab/v2.sh
uv run python -m dip.users issue analyst primary mysql
docker compose up --build -d --wait api
docker compose run --rm --no-deps benchmark
docker compose exec -T api python - < lab/mysql-check.py
uv run python -m lab.check_v2 "$DIP_PORT"
```

Run the issue command in a private terminal. Save the printed token in a
password manager. Open http://127.0.0.1:8012/ as `analyst` with that token as
the Basic password. Switch to [MySQL](http://127.0.0.1:8012/mysql/) for the
index experiment. Use the MySQL URL directly for a MySQL-only account.
`uv run python -m dip.users list` shows scopes. Reissue with only `mysql`
or `primary` to replace both scope and token. Use
`uv run python -m dip.users revoke analyst` to withdraw access immediately.
No dashboard user receives a database password. The standard stack below
remains single-user without this access layer.

- Compare the full scan with the indexed lookup on a synthetic 10,000-row
  temporary table. The chart shows optimizer estimates and 11 measured warm
  round trips per plan. Both runs must return the same expected sum.
- Select a metric in a 15-minute window and refresh after six minutes. The
  outlook uses the preceding 20 valid slots to flag the last point and
  project one 15-second step beyond it. Gaps and resets suppress the result.
- Open **DBA Copilot** after five valid rates. It compares live rates even
  when the chart is pinned. MySQL rates count explicit statements server-wide.
  Activity and lock attribution are unsupported on that target.

For optional CPU inference, run the following in the same shell. The script
fetches the pinned [SmolLM2 135M](https://hub.docker.com/r/ai/smollm2)
quantized model from Docker Hub and verifies its checksum. Allow about
101 MiB for weights plus Docker image storage. No model port is published.

```sh
bash lab/model.sh
export COMPOSE_FILE="$COMPOSE_FILE:compose.model.yaml"
docker compose up -d model api
```

The model orders two verified observations. Only aggregate rates and fixed
text enter inference. An unavailable or invalid answer falls back to rules.
Use `docker compose down` in this shell to stop and retain volumes. Keep
the same project and overlays for restarts. See [architecture and limits](docs/adr/0007-local-multi-engine.md).

## M13 cloud dashboard

The Railway image includes a private PostgreSQL dashboard with mobile sign-in, live 15-second windows and logout. Activation requires an exact trusted hostname and a generated key digest. The local MySQL lab and public demo stay separate. See the [release guide](docs/DEPLOYMENT.md#m13-operator-dashboard).

Run `python -m deploy.railway` to stage the committed API locally without uploading anything. For the disposable HTTPS test, build the dashboard with `npm run build --prefix web` and run `DIP_PORTAL_TEST=1 bash lab/check-resume.sh` with Docker, uv, Node and Playwright Chromium installed.

## Run locally or in Codex Cloud

From the repository root use Docker with Compose v2 and BuildKit, Bash, OpenSSL and Python 3.12. The first build downloads pinned images and locked packages. On Codex Cloud with a managed TLS proxy, first run `export COMPOSE_FILE=compose.yaml:compose.cloud.yaml` to mount the host CA bundle during builds. Use the default Compose file on a standard Docker host.

```sh
sh lab/secrets.sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Expect ready=true, both dependencies available and restricted cross-role visibility. GET /api/v1/live tests the process alone. GET /api/v1/connectivity repeats the database checks. See /api/v1/openapi.json for schemas. Only the API publishes a loopback port. Set DIP_PORT to change the host port.

The one-shot migrator runs before API startup. Keep .secrets private and together with the corresponding volumes. Generation preserves existing passwords. Compose uses container UID 0 to read host-only secret mounts. The standalone Railway image defaults to UID 10001. Run `docker compose down` to stop and retain data. Only for disposable lab resets, `docker compose down -v` permanently deletes both database volumes.

## Investigate locally

Open the loopback URL above after Compose reports healthy. The collector
panel checks current permissions and last success every 15 seconds. The
snapshot stays fixed while you investigate. Select Latest to move it forward.
After two polls, inspect Commits/s. Choose 1m, 5m, 15m or 1h to update
trends, tracked groups and assessments together. Arrows move one window.
The graph breaks across gaps. A dash means no value at the last slot.
Expand the sample table for reasons. All times are UTC.

The default observer is restricted. For a complete investigation including
a real finding, run the following from a fresh checkout on Linux with
Docker Compose 2.24.4+, Bash, OpenSSL and Git. This uses a separate, disposable
PostgreSQL 18 pair. The managed proxy overlay described above also applies.

```bash
docker compose -p dip-m5-build build migrate
docker tag dip-m5-build-migrate dip-m4-local
M4_REVIEW=1 bash lab/m4/run.sh lock 1
```

Allow about 11 minutes for seeding and the paced experiment. After validation,
open the printed loopback URL including its fragment. It selects the exact
intervention minute even if you open it later. The live collector restarts
after the experiment, so later intervals may show a restart gap.

1. Choose Lock waits and inspect the two sampled waits.
2. Open the top tracked group to compare calls, mean milliseconds and waits
   across the four intervals. Press Escape to return.
3. Open Possible lock contention. Compare the one-minute mean with the
   five-minute baseline. Inspect thresholds, alternative explanations,
   the next check and the 25 input samples. Waits alone cannot identify a blocker.

The runner removes the project and volumes after 15 minutes of review or
on Ctrl+C. Keep this lab private. The regular Compose project is independent.

### Frontend checks

Use Node 24 and Python 3.12. Run `uv sync --locked`, `npm ci --prefix web`,
then `(cd web && npx playwright install --with-deps chromium)` and
`bash lab/dashboard.sh`. With a system Chromium already installed, skip
browser installation and set `CHROMIUM_PATH=/usr/bin/chromium` for the script.
It builds local assets, starts a loopback FastAPI instance on 8765 without
database startup, regenerates TypeScript types from OpenAPI, checks the
client and runs synthetic browser tests. Docker builds the UI separately
from the Python runtime. The Railway image remains API-only.

## Monitor the collector locally

The optional M7 overlay adds a private Prometheus and a Grafana viewer.
Use Compose 2.24.4+ on a trusted single-user machine. From the repository
root, use the same project and base files for startup and shutdown. Set
the cloud CA overlay first if required by the local setup above.

```bash
sh lab/secrets.sh
export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml}:compose.monitoring.yaml"
docker compose up --build -d --wait
curl -fsS "http://127.0.0.1:${DIP_PORT:-8000}/metrics"
```

Open [DIP collector](http://127.0.0.1:3030/d/dip-collector) locally.
Set `DIP_GRAFANA_PORT` before startup to change the port. Access is anonymous
and read-only. Never forward this port or expose it on a public network.
Prometheus has no published port. Grafana reads aggregate health only.
Use `docker compose down` with the same files to stop the project and
preserve the database volumes.

**When DIPCollectorUnavailable fires**

1. Check **Scrape available**. If down, inspect API and Prometheus status
   with `docker compose ps`. Verify the private scrape alias and /metrics.
2. If up but stale, read /api/v1/health even on HTTP 503. Check target
   and repository separately, then inspect last failure and transaction
   freshness. Optional restricted query visibility is expected.
3. Restore the failed dependency. Confirm a new commit, a decreasing age
   and a clear alert. Failures are cumulative until process restart.

Prometheus evaluates every five seconds. It fires after 30 continuous
seconds without a healthy scrape and fresh commit combination. A successful
commit stays fresh for 30 seconds. Expect about a minute from the last
commit to a stale alert. Notifications stay in the local dashboard.
If Prometheus itself stops, the panels may have no data. Check service
health before interpreting a quiet dashboard.

To test both outages in an independent disposable PostgreSQL 18 project,
run `bash lab/monitoring.sh` (or `DIP_BUILD_CA=1 bash lab/monitoring.sh`
with the managed CA). It stops and restarts only its own target and API,
checks the actual rule through Grafana, then removes its project and volumes.
See [ADR 0006](docs/adr/0006-monitoring.md) for metric semantics.

## Read history

After two consecutive healthy polls, inspect the rates and coverage.

```sh
curl -fsS 'http://127.0.0.1:8000/api/v1/metrics?limit=50'
```

Use timezone-aware ISO 8601 `from` and `to` bounds for a UTC slot range (from, to]. The default is one hour and the maximum is 24 hours. Supply `cursor` alone with an optional limit of 1–100 to continue a page. The next cursor keeps the original bounds. Expected and available slot counts cover the entire range. Database rates include monitoring and health-check transactions.

A missing rate has a reason. The first observation after a gap, reset, scope change or restart cannot establish a rate. Active sessions and lock waits are null for restricted observers. A missing target can produce status-only slots. During repository downtime samples are discarded. Health reports last success and staleness by family, process-local failures and last cleanup. An unavailable core probe or core sample older than 30 seconds makes readiness fail. Historical reads still work during target outages.

## Validate

The default lab stays on PostgreSQL 16. The 18 test uses Compose 2.24.4+ with a separate volume layout. For the existing Railway pair see [Railway setup (한국어)](docs/RAILWAY_KO.md).

```sh
# Fast feedback with uv 0.13.9
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run pytest -q tests/test_api.py tests/test_history.py tests/test_analysis.py

# Full suite including fresh Compose instances, ACLs, migrations and outages
PG_MAJOR=16 bash lab/check.sh
PG_MAJOR=18 bash lab/check.sh
```

If the home cache is read-only, set UV_CACHE_DIR to a writable directory. The full check creates a randomly named Compose project on a dynamic loopback port and deletes its volumes on exit. Run on a trusted local Docker daemon with the supplied configuration only. It temporarily changes grants and removes the extension in that disposable project. Never point the lab at an external database.

## Project map

- dip/ contains the FastAPI factory, secret configuration, collector, history API, SQLAlchemy Core models and adapters/ protocol and PostgreSQL implementation.
- migrations/ holds the Alembic environment and revision history.
- lab/ bootstraps isolated databases and runs integration checks. tests/ holds Pytest contracts and permission tests.
- .github/workflows/ runs CI. Dockerfile and railway.toml prepare future private hosting.

Read the [vision](docs/PROJECT_VISION.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md), [security](docs/SECURITY.md), [deployment plan](docs/DEPLOYMENT.md), [tests](docs/TEST_STRATEGY.md), [research questions](docs/RESEARCH_QUESTIONS.md), [roadmap](docs/ROADMAP.md) and [execution record](PLANS.md). Follow [AGENTS.md](AGENTS.md). The live dashboard is local only. Further milestones and paid deployment require separate approval.

For existing Railway databases and roles see [one-shot setup](docs/RESUME_KO.md). Test locally with `PG_MAJOR=18 bash lab/check-resume.sh`.

## Explainable query analysis

On existing deployments coordinate [migration 0004](docs/DEPLOYMENT.md#upgrading-to-m3) before releasing the new API. Compose runs migrations on startup.

```sh
curl -fsS 'http://127.0.0.1:8000/api/v1/queries?limit=10'
curl -fsS 'http://127.0.0.1:8000/api/v1/findings?limit=10'
```

The same time bounds and cursor convention as metrics apply. Use a completed range with a sample at or before its lower bound. Rankings require continuous tracked observations. Each group includes interval totals, measured calls/s, weighted mean, and comparison against the preceding five minutes when available. Follow a group UUID at GET /api/v1/queries/{group_id} for its interval timeline. Lock counts are null when unavailable.

The findings list contains minute assessments. Follow each nested finding UUID at GET /api/v1/findings/{finding_id} for frozen arithmetic and the 25 cumulative observations. Version 1 compares the last complete minute against the prior five. See [rule thresholds](docs/ARCHITECTURE.md) and [replay semantics](docs/adr/0004-analysis.md). Restricted production observers may see insufficient evidence indefinitely. Do not expand production grants to populate these endpoints.

### M4 disposable experiments

Run from the repository root on Linux with Docker Compose v2, Python 3.12,
OpenSSL and a Docker daemon that can mount the working directory and temporary
files. Reserve at least 35 GiB of free Docker storage for the parallel suite
and allow 40 minutes or more. Use a quiet, dedicated host for comparisons.

```bash
bash lab/m4/suite.sh
# In Codex Cloud with the managed build CA, use this instead
DIP_BUILD_CA=1 bash lab/m4/suite.sh
```

The suite builds a local image, runs a safety smoke test, five pairs, a
seven-day history benchmark, three repetitions per scenario and a timing
sweep. Each project removes its own volumes on exit. Keep the terminal open.
Review the printed batch path under ignored `measurements/` for the manifest,
individual events and exit codes. After an interrupted suite, preserve the
failed runs and check for leftover projects with `docker compose ls -a`.
Never point this lab at Railway or reuse its credentials.

With the local image already built, run one case with
`bash lab/m4/run.sh lock 1`. See the [measurement report](docs/M4_REPORT.md)
for interpretation and [protocol](docs/TEST_STRATEGY.md) for acceptance.

## M14 workspace lab

Exercise signup, login, organization isolation and logout on disposable
PostgreSQL with local HTTPS. Requires Docker, uv, Node 24 and Chromium.
From the repository root run

```sh
uv sync --locked
npm ci --prefix web
(cd web && npx playwright install chromium)
npm run build --prefix web
DIP_TENANT_TEST=1 bash lab/check-resume.sh
```

The script generates temporary credentials, creates the workspace role and
schema, runs `alembic -n tenants upgrade head` twice, tests two mobile
browser contexts and removes the lab. Set CHROMIUM_PATH to use an installed
browser. The [account lab](docs/adr/0009-workspaces.md) has no DB enrollment
or access to the private dashboard. No Railway configuration is needed.

## M15 outbound PostgreSQL agent

Run the [workspace lab](#m14-workspace-lab) above. It now also starts
`python -m dip.agent --once` against a disposable PostgreSQL instance
and checks that only the correct organization sees the result. Look for
`Agent delivery status 201` and `Resume tests passed`.

The agent keeps the observer password on the installation side. It sends
only a 15-second UTC slot and cumulative commits and rollbacks through
verified HTTPS. Without `--once` it polls sequentially every 15 seconds.
This version is fixed to the local TLS lab. Interactive enrollment and token rotation
are available in M16. See [ADR 0010](docs/adr/0010-agent.md).

## M16 register a PostgreSQL agent

Try the complete flow on one computer with Docker, uv and Node 24. Use
only synthetic credentials. Run from the repository root in a terminal.

```sh
uv sync --locked
npm ci --prefix web
npm run build --prefix web
DIP_ENROLL_DEMO=1 bash lab/check-resume.sh
```

1. Wait for the installation prompt. The script exercises deliberate
   failure cases during setup. Open `https://localhost:8444/` on the same
   machine. Verify the temporary certificate’s SHA-256 fingerprint against
   the terminal. Stop if it differs.
2. Create a workspace and register a PostgreSQL alias such as `orders-lab`.
   This labels the disposable DB. Its password stays with the local agent.
3. Copy the one-time token into the hidden terminal prompt. The agent
   starts v2 sampling. Return to the workspace and refresh after 15 seconds.
   Press Enter to pause the agent and return to the token prompt.
4. Under **Manage token**, confirm and rotate or revoke. A replaced token
   returns 401. The new token must send a newer sample. Revocation removes
   the installation from the active list.
5. Submit a blank prompt to stop the server and remove the lab databases.

This flow is loopback-only. It does not enroll external databases or
require Railway. For automated checks use the [workspace lab](#m14-workspace-lab).

## M17 · Installation alerts and history

Use the [interactive lab](#m16-register-a-postgresql-agent) with synthetic
PostgreSQL. No Railway changes or external notification account are needed.

1. After registering, start the agent from the hidden prompt. Refresh the
   workspace to see last heartbeat, observation status and pending samples.
   Open **Sample history** to compare the last hour of rates.
2. Open **Alert policy**. The signal and delivery timeout defaults to 60
   seconds and the observation threshold to three failed polls. Save,
   mute for one hour or disable. The alert inbox is private to the owner.
3. Pause the terminal agent with Enter. Leave the server running. After
   about 75 seconds refresh and acknowledge the signal incident. This
   records acknowledgement without closing the incident.
4. Enter the same token again. After two fresh heartbeats and an evaluation
   tick, refresh to see recovery. Pause and submit a blank token to finish.

The server evaluates in the background every 15 seconds. Refresh to see
changes. Delivery is in-app only. The signal rule reports lost contact,
not the cause. Database failures require distinct failed polls. Delivery
delay requires continued successful observation reports without timely
samples. These rules do not diagnose SQL performance.

For an already configured isolated lab process, use
`python -m dip.agent --spool .secrets/agent-queue` with a private directory
per installation. Omitting the flag keeps v1 compatibility on legacy
installations. V2 takeover requires a fresh credential to go back to v1.
The [workspace test](#m14-workspace-lab) exercises both protocols and
[ADR 0012](docs/adr/0012-alerts.md) records limits and recovery semantics.

## Multi-engine workspace lab

Run `CHROMIUM_PATH=/usr/bin/chromium DIP_TENANT_TEST=1 bash lab/check-resume.sh`
with the dashboard dependencies installed to exercise disposable PostgreSQL
and MySQL 8.4 over TLS. For a separately configured synthetic MySQL lab,
use `uv run python -m dip.agent --engine mysql --spool ./mysql-pending`
with a fresh installation token, the existing agent environment, a CA bundle
covering both localhost endpoints, the exact grants in lab/mysql-init.sh and
TARGET_PORT set to the MySQL loopback port (default 3306). Keep the spool
private. MySQL counts explicit commands, PostgreSQL counts transactions.
Wait categories in the metrics JSON are sampled active sessions.

## M18 · Query performance and DBA Copilot

In the isolated workspace open **Query performance** under a v2 installation.
Use the topic links to inspect latency, volume or possible lock contention.
**Previous 6 min** moves through retained history. **Inspect evidence JSON**
shows sample references, thresholds, exclusions and comparisons.

A ranking requires 25 consecutive 15-second observations, statement access
and at least 20 calls per group in each window. Restricted lab accounts may
show insufficient evidence indefinitely. Do not broaden their permissions.
The tenant browser test above sends a complete synthetic slowdown with waits.
The API and measurement units are described in [Data model](docs/DATA_MODEL.md).

Run `uv run pytest -q tests/test_performance.py` for deterministic validation.
For the optional model fixture, prepare the verified weights with
`bash lab/model.sh` and cache the pinned image with
`docker compose -f compose.model.yaml pull model`. Run
`bash lab/query-model.sh` on a trusted host with port 18080 free. It starts
a temporary loopback-only server and stops it on exit. The workspace uses
rules unless DIP_COPILOT=1 and the trusted local model is listening on
127.0.0.1:18080. See [validation results](docs/M18_VALIDATION.md).

## M19 remote agent

[Install, verify, upgrade and roll back](docs/AGENT_INSTALL.md) in a
disposable lab. [Independent network test plan](docs/M19_REMOTE_KO.md)
covers the remaining hosted acceptance checks.
