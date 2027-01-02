#!/usr/bin/env bash
# Synthetic managed-store rehearsal. No provider credentials or external endpoint.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
if [[ ${1:-} == desktop-ci || ${1:-} == desktop-gui ]]; then
  [[ -z ${PYTHONOPTIMIZE:-} && -z ${PG_MAJOR:-} ]] || exit 2
  [[ ${DOCKER_HOST:-unix://} == unix://* && $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]] || exit 2
fi
if [[ ${1:-} == desktop-gui ]]; then
  [[ -t 0 && -t 1 && $# == 2 && $2 == --disposable-lab ]] || exit 2
  .venv/bin/python - <<'PYTHON'
import socket
with socket.create_server(("127.0.0.1", 443)), socket.create_server(("127.0.0.1", 9443)), socket.create_server(("127.0.0.1", 55433)):
    pass
PYTHON
fi
# The live private store runs PostgreSQL 17, and so does its backup tool.
if [[ ${1:-} == private ]]; then PG_MAJOR=${PG_MAJOR:-17}; fi
tmp=$(mktemp -d)
name=dip-managed-$(openssl rand -hex 8)
cleanup() {
  if [[ -n ${edge_pid:-} ]]; then kill "$edge_pid" 2>/dev/null || true; fi
  docker rm -fv "$name-restore" "$name-agent" "$name-workload" "$name-target" "$name-try" >/dev/null 2>&1 || true
  docker volume rm "$name-spool" "$name-scrap" >/dev/null 2>&1 || true
  docker rm -fv "$name-ingress" "$name-stubbed" "$name-edge" "$name-gateway" "$name-web" "$name-api" "$name" >/dev/null 2>&1 || true
  docker network rm "$name-site" "$name-in" "$name-front" "$name-back" "$name-net" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
openssl req -new -x509 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=DNS:localhost,DNS:db.aaaaaaaaaaaaaaaaaaaa.supabase.co \
  -keyout "$tmp/server.key" -out "$tmp/server.crt" 2>/dev/null
chmod 644 "$tmp/server.crt"
docker create --name "$name" -p 127.0.0.1::5432 -e POSTGRES_USER=bootstrap -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" \
  "postgres:${PG_MAJOR:-18}-bookworm" -c ssl=on -c ssl_cert_file=/server.crt -c ssl_key_file=/server.key >/dev/null
tar -C "$tmp" --owner=999 --group=999 -cf - server.key server.crt | docker cp -a - "$name:/"
docker start "$name" >/dev/null
for i in {1..45}; do
  if docker exec "$name" pg_isready -h 127.0.0.1 -U bootstrap -d postgres >/dev/null; then break; fi
  sleep 1
done
admin() {
  docker exec -i "$name" psql -XqAt -U bootstrap -d postgres -v ON_ERROR_STOP=1 "$@"
}
admin -c "CREATE TABLE public.keep_me(id int); CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role"
admin -c "CREATE ROLE postgres LOGIN CREATEROLE; GRANT CREATE ON DATABASE postgres TO postgres WITH GRANT OPTION; GRANT CONNECT ON DATABASE postgres TO postgres WITH GRANT OPTION"
admin -c "SET ROLE postgres" -f - < deploy/supabase.sql
for role in workspace migrator receiver dip_maintenance; do
  key=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$key" "$key" | admin -c "\\password $role"
  admin -c "SET ROLE postgres; ALTER ROLE $role LOGIN"
  printf %s "$key" > "$tmp/$role"
done
port=$(docker port "$name" 5432/tcp)
if [[ ${1:-} == workspace || ${1:-} == desktop-ci || ${1:-} == desktop-gui ]]; then
  unset PG_MAJOR
  .venv/bin/python -m lab.check_workspace "$tmp" "${port##*:}" "$name" "$1"
  exit 0
fi
if [[ ${1:-} == private ]]; then
  # The actual service images with the reviewed app.dipcloud.dev settings.
  unset PG_MAJOR
  key=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$key" "$key" | admin -c "\password postgres"
  printf %s "$key" > "$tmp/postgres"
  docker network create --internal "$name-net" >/dev/null
  docker network connect --alias db.aaaaaaaaaaaaaaaaaaaa.supabase.co "$name-net" "$name"
  .venv/bin/python -m lab.check_private "$tmp" "${port##*:}" "$name"
  exit 0
fi
.venv/bin/python -m lab.check_managed "$tmp" "${port##*:}"
if [[ ${1:-} == metrics ]]; then
  admin -c "CREATE ROLE dip_metrics LOGIN"
  key=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$key" "$key" | admin -c "\password dip_metrics"
  printf %s "$key" > "$tmp/dip_metrics"
  unset PG_MAJOR
  .venv/bin/python -m lab.check_metrics "$tmp" "${port##*:}"
  exit 0
fi
if [[ ${1:-} == measured ]]; then
  admin -c "CREATE DATABASE lab"
  admin -c "REVOKE ALL ON DATABASE lab FROM PUBLIC; CREATE ROLE observer LOGIN; GRANT CONNECT ON DATABASE lab TO observer"
  key=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$key" "$key" | admin -c "\password observer"
  printf %s "$key" > "$tmp/observer"
  .venv/bin/python -m lab.check_measured "$tmp" "${port##*:}"
  exit 0
fi
[[ $(admin -c "SELECT to_regclass('public.keep_me') IS NOT NULL AND to_regclass('public.alembic_version') IS NULL") == t ]]
# Restore into a separate database in the disposable cluster. Preserve ACLs.
admin -c "CREATE DATABASE restored"
docker exec "$name" pg_dump -U bootstrap -d postgres -Fc -n tenancy |
  docker exec -i "$name" pg_restore -U bootstrap -d restored --exit-on-error --single-transaction
[[ $(docker exec "$name" psql -XqAt -U bootstrap -d restored -c "
  SELECT version_num='t007' AND (SELECT count(*) FROM tenancy.observation)=1
    AND has_function_privilege('receiver','tenancy.remote_push(text,boolean,jsonb)','EXECUTE')
    AND NOT has_table_privilege('receiver','tenancy.observation','SELECT')
  FROM tenancy.alembic_version") == t ]]
echo "Verified synthetic restore and receiver ACL"
if [[ ${DIP_RECEIVER_TEST:-0} == 1 ]]; then
  source lab/receiver.inc.sh
fi
if [[ ${DIP_RETENTION_TEST:-0} == 1 ]]; then
  docker exec "$name" mkdir /tmp/dip-retention
  tar -cf - deploy/demo_retention*.sql lab/demo_*.sql lab/check-demo-retention.sh |
    docker exec -i "$name" tar -xf - -C /tmp/dip-retention
  .venv/bin/python -m deploy.demo_install 00000000-0000-4000-8000-00000000000{1,2,3} |
    docker exec -i "$name" sh -c 'cat >/tmp/dip-retention/console.sql'
  docker exec "$name" bash /tmp/dip-retention/lab/check-demo-retention.sh
  key=$(openssl rand -hex 32)
  printf '%s' "$key" >"$tmp/dip_demo_cleanup"
  .venv/bin/python -m deploy.hosted verifier <"$tmp/dip_demo_cleanup" |
    sed "s/.*/ALTER ROLE dip_demo_cleanup LOGIN PASSWORD '&';/" |
    docker exec -i "$name" psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d postgres
  .venv/bin/python -m lab.check_cleanup "$tmp" "${port##*:}"
  # Restore the synthetic archive with independent cluster roles and no network.
  docker run -d --network none --name "$name-restore" -e POSTGRES_USER=bootstrap \
    -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" "postgres:${PG_MAJOR:-18}-bookworm" >/dev/null
  restored() {
    docker exec -i "$name-restore" psql -XqAt -v ON_ERROR_STOP=1 -U bootstrap -d postgres "$@"
  }
  for i in {1..45}; do
    if docker exec "$name-restore" pg_isready -h 127.0.0.1 -U bootstrap -d postgres >/dev/null; then break; fi
    sleep 1
  done
  for role in migrator workspace receiver dip_maintenance dip_demo_cleanup; do
    restored -c "CREATE ROLE $role NOLOGIN NOINHERIT"
  done
  docker exec "$name" pg_dump -U bootstrap -d retention -Fc -n tenancy |
    docker exec -i "$name-restore" pg_restore -U bootstrap -d postgres --exit-on-error --single-transaction
  restored < deploy/demo_retention_guard.sql
  check="SELECT * FROM tenancy.demo_scope; SELECT pg_get_functiondef('tenancy.prune_demo()'::regprocedure)"
  expected=$(docker exec "$name" psql -XqAt -U bootstrap -d retention -c "$check")
  actual=$(restored -c "$check")
  [[ -n $expected && $expected == "$actual" ]]
  restored <<'SQL'
DO $$ BEGIN
  ASSERT (SELECT count(*) FROM tenancy.demo_scope)=1;
  ASSERT (SELECT version_num FROM tenancy.alembic_version)='t007';
  ASSERT has_function_privilege('receiver','tenancy.remote_push(text,boolean,jsonb)','EXECUTE');
  ASSERT has_function_privilege('dip_maintenance','tenancy.prune(integer)','EXECUTE');
  ASSERT NOT has_function_privilege('receiver','tenancy.prune_demo()','EXECUTE');
  ASSERT NOT has_function_privilege('dip_maintenance','tenancy.prune_demo()','EXECUTE');
END $$;
UPDATE tenancy.installation SET engine='postgresql';
SET ROLE dip_demo_cleanup;
DO $$ BEGIN ASSERT tenancy.prune_demo()=0; END $$;
SQL
  echo "Verified independent synthetic retention restore"
fi
admin -c 'GRANT USAGE ON SCHEMA tenancy TO anon'
.venv/bin/python -m lab.check_managed "$tmp" "${port##*:}" reject
admin -c 'REVOKE USAGE ON SCHEMA tenancy FROM anon'
admin -c 'ALTER ROLE receiver CREATEDB'
CHECK_RECEIVER=1 .venv/bin/python -m lab.check_managed "$tmp" "${port##*:}" reject
