# Database Intelligence Platform (DIP)

M1 probes one synthetic PostgreSQL 16 target and checks a separate telemetry database. The API reports visibility limits before collection begins. Polling, findings and the dashboard are future milestones.

## Run locally or in Codex Cloud

From the repository root use Docker with Compose v2 and BuildKit, Bash, OpenSSL and Python 3.12. The first build downloads pinned images and locked packages. On Codex Cloud with a managed TLS proxy, first run `export COMPOSE_FILE=compose.yaml:compose.cloud.yaml` to mount the host CA bundle during builds. Use the default Compose file on a standard Docker host.

```sh
sh lab/secrets.sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Expect ready=true, both dependencies available and restricted cross-role visibility. GET /api/v1/live tests the process alone. GET /api/v1/connectivity repeats the database checks. See /api/v1/openapi.json for schemas. Only the API publishes a loopback port. Set DIP_PORT to change the host port.

The one-shot migrator runs before API startup. Keep .secrets private and together with the corresponding volumes. Generation preserves existing passwords. Compose uses container UID 0 to read host-only secret mounts. The standalone Railway image defaults to UID 10001. Run `docker compose down` to stop and retain data. Only for disposable lab resets, `docker compose down -v` permanently deletes both database volumes.

## Validate

```sh
# Fast feedback with uv 0.13.9
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run pytest -q tests/test_api.py

# Full suite including fresh Compose instances, ACLs, migrations and outages
bash lab/check.sh
```

If the home cache is read-only, set UV_CACHE_DIR to a writable directory. The full check creates a randomly named Compose project on a dynamic loopback port and deletes its volumes on exit. Run on a trusted local Docker daemon with the supplied configuration only. It temporarily changes grants and removes the extension in that disposable project. Never point the lab at an external database.

## Project map

- dip/ contains the FastAPI factory, secret configuration, SQLAlchemy Core model and adapters/ protocol and PostgreSQL implementation.
- migrations/ holds the Alembic environment and revision history.
- lab/ bootstraps isolated databases and runs integration checks. tests/ holds Pytest contracts and permission tests.
- .github/workflows/ runs CI. Dockerfile and railway.toml prepare future private hosting.

Read the [vision](docs/PROJECT_VISION.md), [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md), [security](docs/SECURITY.md), [deployment plan](docs/DEPLOYMENT.md), [tests](docs/TEST_STRATEGY.md), [research questions](docs/RESEARCH_QUESTIONS.md), [roadmap](docs/ROADMAP.md) and [execution record](PLANS.md). Follow [AGENTS.md](AGENTS.md). No paid deployment or M2 work is authorized.
