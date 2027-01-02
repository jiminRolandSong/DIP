#!/usr/bin/env bash
# Synthetic target and acknowledgment fixture on random loopback ports.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
major=${PG_MAJOR:-16}
unset PG_MAJOR
[[ $major == 16 || $major == 17 || $major == 18 ]]
[[ ${DOCKER_HOST:-unix://} == unix://* && $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]]
tmp=$(mktemp -d)
name=dip-preflight-$(openssl rand -hex 8)
cleanup() {
  docker rm -fv "$name" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
openssl req -new -x509 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=DNS:localhost \
  -keyout "$tmp/server.key" -out "$tmp/server.crt" 2>/dev/null
chmod 644 "$tmp/server.crt"
docker create --name "$name" -p 127.0.0.1::5432 -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" \
  "postgres:$major-bookworm" -c ssl=on -c ssl_cert_file=/server.crt -c ssl_key_file=/server.key \
  -c shared_preload_libraries=pg_stat_statements >/dev/null
tar -C "$tmp" --owner=999 --group=999 -cf - server.key server.crt | docker cp -a - "$name:/"
docker start "$name" >/dev/null
for i in {1..45}; do
  if docker exec "$name" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
port=$(docker port "$name" 5432/tcp)
probe() { .venv/bin/python -m dip.preflight "$tmp/profile" "$@"; }
probe --init --host localhost --port "${port##*:}" --database postgres --endpoint https://receiver.test
cp "$tmp/server.crt" "$tmp/profile/target.crt"
key=$(openssl rand -hex 32)
printf '%s\n' "$key" > "$tmp/profile/password"
admin() { docker exec -i "$name" psql -XqAt -v ON_ERROR_STOP=1 -U postgres "$@"; }
# An unmodified database must work. PUBLIC keeps its default TEMP privilege.
admin -c 'GRANT CREATE ON SCHEMA public TO PUBLIC'
if admin < deploy/observer.sql > "$tmp/role" 2>&1; then exit 1; fi
grep -q 'Review inherited PUBLIC' "$tmp/role"
admin -c 'REVOKE CREATE ON SCHEMA public FROM PUBLIC'
admin < deploy/observer.sql
if admin < deploy/observer.sql > "$tmp/reuse" 2>&1; then exit 1; fi
grep -q 'already exists' "$tmp/reuse"
printf '%s\n%s\n' "$key" "$key" | admin -c '\password observer'
admin -c 'ALTER ROLE observer CREATEDB'
if result=$(probe); then exit 1; fi
[[ $result == "PostgreSQL probe: denied"*"create roles or databases"* ]]
admin -c 'ALTER ROLE observer NOCREATEDB'
openssl req -new -x509 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=DNS:localhost \
  -keyout "$tmp/cloud.key" -out "$tmp/cloud.crt" 2>/dev/null
openssl rand -hex 22 | cut -c1-43 > "$tmp/token"
install=(./dip-agent install "$tmp/installed" --host localhost --port "${port##*:}" --database postgres
  --endpoint https://receiver.test --target-ca "$tmp/server.crt" --cloud-ca "$tmp/cloud.crt"
  --token-file "$tmp/token" --password-file "$tmp/profile/password")
"${install[@]}"
if "${install[@]}" > "$tmp/duplicate"; then exit 1; fi
[[ $(stat -c %a "$tmp/installed/profile/password") == 600 ]]
if output=$(./dip-agent status "$tmp/installed"); then exit 1; fi
[[ $output == *'"heartbeat": "unknown"'* ]]
result=$(./dip-agent doctor "$tmp/installed")
[[ $result == *'"transactions": "available"'* && ! -e "$tmp/installed/data/queue.sqlite" ]]
result=$(probe)
echo "$result"
[[ $result == *'"transactions": "available"'* && $result == *'"scope": "observer"'* ]]
[[ $result == *'"warnings": ["PUBLIC may create temporary tables'* ]]
sed -i 's/localhost/127.0.0.1/' "$tmp/profile/agent.toml"
if result=$(probe); then exit 1; fi
[[ $result == "PostgreSQL probe: unavailable" ]]
echo "Rejected overprivileged role and TLS name mismatch"
.venv/bin/python -m lab.check_cli "$tmp" "${port##*:}"
# Simulate credential rotation and a full restart of this disposable target.
sed -i "s/127.0.0.1/localhost/" "$tmp/profile/agent.toml"
openssl rand -hex 32 > "$tmp/profile/password"
if result=$(probe); then exit 1; fi
[[ $result == "PostgreSQL probe: unavailable" ]]
printf '%s\n' "$key" > "$tmp/profile/password"
docker restart "$name" >/dev/null
for i in {1..45}; do
  if docker exec "$name" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
# Docker may reassign the ephemeral loopback port on restart.
port=$(docker port "$name" 5432/tcp)
sed -i "s/^port = .*/port = ${port##*:}/;s/127.0.0.1/localhost/" "$tmp/profile/agent.toml"
result=$(probe)
[[ $result == *'"transactions": "available"'* ]]
echo "Verified fresh probe after target restart"
.venv/bin/python -m lab.check_own_database "$tmp" "$name" "${port##*:}"
