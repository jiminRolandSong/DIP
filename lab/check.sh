#!/bin/bash
# Use a fresh project. No admin secrets enter API or test containers.
set -euo pipefail
export COMPOSE_PROJECT_NAME="dip-check-$(openssl rand -hex 8)" DIP_PORT=0
case "${PG_MAJOR:-16}" in
  16) ;;
  18) export COMPOSE_FILE="${COMPOSE_FILE:-compose.yaml}:compose.pg18.yaml" ;;
  *) echo "Expected PG_MAJOR 16 or 18" >&2; exit 1 ;;
esac
sh lab/secrets.sh
trap 'docker compose --profile lab down --volumes' EXIT
docker compose up --build --wait -d
for service in target store; do
  version=$(docker compose exec -T "$service" psql -XAt -U postgres -d postgres -c 'SHOW server_version_num')
  [[ $((version / 10000)) == "${PG_MAJOR:-16}" ]]
  echo "Verified $service server_version_num $version"
  # A second run must stop before touching any role or password.
  if result=$(docker compose exec -T "$service" psql -X -U postgres -d postgres -f "/deploy/$service.sql" </dev/null 2>&1); then
    echo "Unexpected bootstrap success" >&2
    exit 1
  fi
  [[ "$result" == *"Expected a fresh dedicated"* ]]
done
docker compose run --rm --build tests
docker compose run --rm --no-deps migrate alembic upgrade head
docker compose run --rm --no-deps migrate alembic check
address=$(docker compose port api 8000)
curl -fsS "http://$address/" | grep -q dashboard.js
curl -fsS "http://$address/dashboard.js" >/dev/null

target_sql() {
  docker compose exec -T target psql -X -v ON_ERROR_STOP=1 -U postgres -d lab -c "$1"
}

probe() {
  python3 - "$address" "$@" <<'PY'
import json, sys, urllib.request, urllib.error
address, status, expected = sys.argv[1:]
try:
    response = urllib.request.urlopen(f"http://{address}/api/v1/health", timeout=15)
except urllib.error.HTTPError as error:
    response = error
body = json.load(response)
assert response.status == int(status), body
if response.status == 200:
    assert body["capabilities"]["statements"] == expected, body
    if expected == "available":
        assert body["capabilities"]["wait_attribution"] == "available", body
else:
    assert body[expected] != "available", body
    assert body["repository" if expected == "target" else "target"] == "available", body
print("Verified", status, expected)
PY
}

probe 200 restricted
target_sql "GRANT pg_read_all_stats TO observer"
probe 200 available
docker compose run --rm --no-deps -e DIP_SESSION_FULL=1 tests pytest -q tests/test_lab.py::test_session_visibility
python3 lab/history.py "$address" full
docker compose exec -T store psql -XAt -U postgres -d telemetry -v ON_ERROR_STOP=1 -c \
  "SELECT EXISTS (SELECT FROM group_point)" | grep -qx t
target_sql "REVOKE pg_read_all_stats FROM observer"
target_sql "REVOKE EXECUTE ON FUNCTION public.pg_stat_statements(boolean) FROM PUBLIC"
probe 200 denied
target_sql "DROP EXTENSION pg_stat_statements"
probe 200 absent
# Run these read-only identity checks inside the disposable database containers.
# Cluster identity distinguishes persisted data from a newly seeded volume.
volume_state() {
  docker compose exec -T target psql -XAt -v ON_ERROR_STOP=1 -U postgres -d lab -c "
    SELECT system_identifier, (SELECT array_agg(id ORDER BY id) FROM synthetic.orders)
    FROM pg_control_system()"
  docker compose exec -T store psql -XAt -v ON_ERROR_STOP=1 -U postgres -d telemetry -c "
    SELECT system_identifier, version_num, 'public.target'::regclass
    FROM pg_control_system(), alembic_version"
}

before=$(volume_state)
for service in target store; do
  docker compose stop "$service"
  if [ "$service" = store ]; then probe 503 repository; else probe 503 target; fi
  if [ "$service" = target ]; then
    python3 lab/history.py "$address" source_down
  else
    python3 lab/history.py "$address" storage_down
    # Span a full UTC slot even if recovery retries inside the current slot.
    sleep 33
  fi
  docker compose up -d --wait "$service"
  if [ "$service" = target ]; then
    python3 lab/history.py "$address" source_back
  else
    python3 lab/history.py "$address" storage_back
  fi
  probe 200 absent
  after=$(volume_state)
  if [[ "$before" != "$after" ]]; then
    echo "Database state changed after restarting $service" >&2
    exit 1
  fi
  echo "Verified persistence after restarting $service"
done
docker compose restart api
docker compose up --wait -d --no-deps --no-recreate api
python3 lab/history.py "$(docker compose port api 8000)" restart
