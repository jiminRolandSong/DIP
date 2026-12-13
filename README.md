# Database Intelligence Platform (DIP)

M3 samples a synthetic PostgreSQL 16 or 18 target every 15 seconds. A separate telemetry database retains seven days of history. The API distinguishes measured zero, restricted visibility, collection failures and missing intervals. Versioned findings link to their input observations. The dashboard remains a future milestone.

## Run locally or in Codex Cloud

From the repository root use Docker with Compose v2 and BuildKit, Bash, OpenSSL and Python 3.12. The first build downloads pinned images and locked packages. On Codex Cloud with a managed TLS proxy, first run `export COMPOSE_FILE=compose.yaml:compose.cloud.yaml` to mount the host CA bundle during builds. Use the default Compose file on a standard Docker host.

```sh
sh lab/secrets.sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Expect ready=true, both dependencies available and restricted cross-role visibility. GET /api/v1/live tests the process alone. GET /api/v1/connectivity repeats the database checks. See /api/v1/openapi.json for schemas. Only the API publishes a loopback port. Set DIP_PORT to change the host port.

The one-shot migrator runs before API startup. Keep .secrets private and together with the corresponding volumes. Generation preserves existing passwords. Compose uses container UID 0 to read host-only secret mounts. The standalone Railway image defaults to UID 10001. Run `docker compose down` to stop and retain data. Only for disposable lab resets, `docker compose down -v` permanently deletes both database volumes.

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

Read the [vision](docs/PROJECT_VISION.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md), [security](docs/SECURITY.md), [deployment plan](docs/DEPLOYMENT.md), [tests](docs/TEST_STRATEGY.md), [research questions](docs/RESEARCH_QUESTIONS.md), [roadmap](docs/ROADMAP.md) and [execution record](PLANS.md). Follow [AGENTS.md](AGENTS.md). No paid deployment or M3 work is authorized.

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
