#!/bin/bash
# Use a fresh project. No admin secrets enter API or test containers.
set -euo pipefail
export COMPOSE_PROJECT_NAME="dip-check-$(openssl rand -hex 8)" DIP_PORT=0
sh lab/secrets.sh
trap 'docker compose --profile lab down --volumes' EXIT
docker compose up --build --wait -d
docker compose run --rm --build tests
docker compose run --rm --no-deps migrate alembic upgrade head
docker compose run --rm --no-deps migrate alembic check
address=$(docker compose port api 8000)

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
target_sql "REVOKE pg_read_all_stats FROM observer"
target_sql "REVOKE EXECUTE ON FUNCTION public.pg_stat_statements(boolean) FROM PUBLIC"
probe 200 denied
target_sql "DROP EXTENSION pg_stat_statements"
probe 200 absent
for service in target store; do
  docker compose stop "$service"
  if [ "$service" = store ]; then probe 503 repository; else probe 503 target; fi
  docker compose up -d --wait "$service"
  probe 200 absent
done
