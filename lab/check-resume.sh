#!/usr/bin/env bash
set -euo pipefail
umask 077
tmp=$(mktemp -d)
name=dip-resume-$(openssl rand -hex 6)
cleanup() {
  docker rm -fv "$name-mysql" "$name-lab" "$name-telemetry" >/dev/null 2>&1 || true
  if [[ -n ${DIP_STANDARD_DIR:-} ]]; then docker volume rm "$name-socket" >/dev/null 2>&1 || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
export DIP_CA_FILE="$tmp/server.crt" TARGET_HOST=localhost STORE_HOST=localhost
openssl req -new -x509 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=DNS:localhost,DNS:target.test,DNS:store.test \
  -keyout "$tmp/server.key" -out "$DIP_CA_FILE" 2>/dev/null
for key in OBSERVER_PASSWORD MIGRATOR_PASSWORD RUNTIME_PASSWORD TARGET_ADMIN_PASSWORD STORE_ADMIN_PASSWORD; do
  export "$key=$(openssl rand -hex 24)"
done
query() {
  docker exec "$name-$1" psql -XAt -U postgres -d "$1" -v ON_ERROR_STOP=1 -c "$2"
}
for db in lab telemetry; do
  export POSTGRES_PASSWORD="$TARGET_ADMIN_PASSWORD"
  if [[ $db == telemetry ]]; then export POSTGRES_PASSWORD="$STORE_ADMIN_PASSWORD"; fi
  docker create --name "$name-$db" -e POSTGRES_PASSWORD -e POSTGRES_DB="$db" -p 127.0.0.1::5432 \
    "postgres:${PG_MAJOR:-18}-bookworm" -c ssl=on -c ssl_cert_file=/server.crt -c ssl_key_file=/server.key >/dev/null
  chmod 600 "$tmp/server.key"
  chmod 644 "$DIP_CA_FILE"
  tar -C "$tmp" --owner=999 --group=999 -cf - server.key | docker cp -a - "$name-$db:/"
  docker cp "$DIP_CA_FILE" "$name-$db:/server.crt"
  docker start "$name-$db" >/dev/null
  for i in {1..40}; do
    if docker exec "$name-$db" pg_isready -h 127.0.0.1 -U postgres -d "$db" >/dev/null; then break; fi
    sleep 1
  done
  query "$db" 'CREATE DATABASE railway'
  port=$(docker port "$name-$db" 5432/tcp)
  if [[ $db == lab ]]; then export TARGET_PORT=${port##*:}; else export STORE_PORT=${port##*:}; fi
done
query lab 'CREATE ROLE observer LOGIN'
query telemetry 'CREATE ROLE runtime; CREATE ROLE migrator; REVOKE ALL ON DATABASE telemetry FROM PUBLIC'
resume() { uv run python -m deploy.resume "$@"; }
if STORE_HOST=127.0.0.1 resume --apply; then exit 1; fi
query telemetry 'ALTER ROLE runtime CREATEDB'
if resume --apply; then exit 1; fi
query telemetry 'ALTER ROLE runtime NOCREATEDB'
resume
[[ $(query lab "SELECT rolpassword IS NULL FROM pg_authid WHERE rolname='observer'") == t ]]
export DIP_CA_PEM="$(cat "$tmp/server.crt")"
unset DIP_CA_FILE
resume --apply
DIP_CLOUD=1 uv run python - <<'PYTHON'
from dip.adapters.postgres import Postgres
from dip.config import database
assert Postgres(database("observer")).probe().transactions == "available"
PYTHON
query lab 'CREATE ROLE workload NOLOGIN'
resume --apply
query lab 'ALTER ROLE workload LOGIN'
if resume; then exit 1; fi
query lab 'ALTER ROLE workload NOLOGIN'
if RUNTIME_PASSWORD=$(openssl rand -hex 24) resume --apply; then exit 1; fi
[[ $(query telemetry 'SELECT version_num FROM alembic_version') == 0004 ]]
[[ $(query lab "SELECT has_database_privilege('observer','railway','connect')") == f ]]
if [[ ${DIP_PORTAL_TEST:-0} == 1 ]]; then source lab/portal.sh; fi
if [[ ${DIP_ENROLL_DEMO:-0} == 1 || ${DIP_TENANT_TEST:-${DIP_PORTAL_TEST:-0}} == 1 ]]; then source lab/tenants.sh; fi
echo "Resume tests passed"
