#!/usr/bin/env bash
# Shared synthetic shop and local workspace launcher.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mode=$1
shift
case "$mode" in
 local) root=${DIP_PERSONAL_HOME:-"$HOME/.dip-personal"}; prefix=dip-personal ;;
 shop) root=${DIP_SHOP_HOME:-"$HOME/.dip-shop"}; prefix=dip-shop ;;
 *) exit 2 ;;
esac
[[ "$root" == /* && ! -L "$root" ]] || exit 2
root=$(realpath -m -- "$root")
[[ "$root" != "$PWD"* ]] || exit 2
[[ -x .venv/bin/python ]] || { echo 'Run uv sync --locked first.' >&2; exit 2; }
if [[ $mode == local && ${1:-} == discover ]]; then
  exec .venv/bin/python -m dip.onboard discover
fi
[[ ${DOCKER_HOST:-unix://} == unix://* && $(docker context inspect --format '{{.Endpoints.docker.Host}}') == unix://* ]] || exit 2
mkdir -p "$root"
[[ $(stat -c '%u:%a' "$root") == "$(id -u):700" ]] || exit 2
if [[ ! -f "$root/name" ]]; then
  [[ ${1:-} == start ]] || { echo 'Start the workspace first.'; exit 2; }
  (set -C; printf '%s-%s\n' "$prefix" "$(openssl rand -hex 8)" > "$root/name")
fi
name=$(cat "$root/name")
[[ $name =~ ^$prefix-[a-f0-9]{16}$ ]] || exit 2
endpoint=https://localhost:8444
ca="$root/web/server.crt"
if [[ "$mode" == shop && ${1:-} == connect ]]; then
  endpoint=${2:-}
  if [[ "$endpoint" == https://localhost:8445 ]]; then
    ca="$root/rehearsal.crt"
  else
    .venv/bin/python - "$endpoint" <<'PYHOST'
import sys
from dip.cloud_workspace import public_host
url=sys.argv[1]
try:
    valid=url.startswith("https://") and url=="https://"+public_host(url[8:])
except ValueError:
    valid=False
if not valid:
    raise SystemExit("Use the exact HTTPS workspace origin")
PYHOST
    ca=/etc/ssl/certs/ca-certificates.crt
  fi
  [[ -f "$ca" ]] || exit 2
  echo "Confirm this address matches the workspace before pasting a token: $endpoint"
  profile=${3:-default}
else
  profile=${2:-default}
fi
[[ $profile =~ ^[a-z0-9][a-z0-9_-]{0,31}$ ]] || exit 2
agent="$root/agent-$profile"
cert() {
  mkdir "$root/$1"
  openssl req -new -x509 -nodes -days 90 -subj /CN=localhost -addext subjectAltName=DNS:localhost \
    -keyout "$root/$1/server.key" -out "$root/$1/server.crt" 2>/dev/null
  chmod 644 "$root/$1/server.crt"
}
pg() {
  local service=$1
  if [[ ! -f "$root/ready" ]]; then
    cert "$service"
    POSTGRES_PASSWORD="$(openssl rand -hex 32)" docker create --name "$name-$service" -p "127.0.0.1:$2:5432" -e POSTGRES_DB="$3" \
      -e POSTGRES_PASSWORD postgres:18-bookworm \
      -c ssl=on -c ssl_cert_file=/server.crt -c ssl_key_file=/server.key >/dev/null
    tar -C "$root/$service" --owner=999 --group=999 -cf - server.key server.crt | docker cp -a - "$name-$service:/"
  fi
  docker start "$name-$service" >/dev/null
  for i in {1..60}; do
    if docker exec "$name-$service" pg_isready -h 127.0.0.1 -U postgres -d "$3" >/dev/null; then return; fi
    sleep 1
  done
  return 1
}
store() { docker exec -i "$name-store" psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d telemetry "$@"; }
shop() { docker exec -i "$name-shop" psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d shop "$@"; }
isolated() {
  exec env -i PATH="$PATH" HOME="$HOME" DIP_CLOUD=1 DIP_CA_FILE="$root/store/server.crt" STORE_HOST=localhost STORE_PORT=55432 \
    bash -c 'read -r "$1" <&8; exec 8<&-; export "$1"; shift; exec "$@"' dummy "$@"
}
case ${1:-} in
 start)
  exec 9>"$root/lock"
  flock -n 9 || { echo 'Already running.'; exit 2; }
  if [[ ! -f "$root/ready" && ( -d "$root/store" || -d "$root/shop" ) ]]; then
    echo 'Incomplete setup. Preserve this directory and choose a fresh home for this mode.' >&2
    exit 2
  fi
  if [[ $mode == local ]]; then pg store 55432 telemetry; fi
  pg shop 55433 shop
  if [[ ! -f "$root/ready" ]]; then
    if [[ $mode == local ]]; then
      cert web
      store -c 'CREATE ROLE migrator LOGIN; CREATE ROLE workspace LOGIN; CREATE SCHEMA tenancy AUTHORIZATION migrator'
      for role in workspace migrator; do
        key=$(openssl rand -hex 32)
        printf '%s\n%s\n' "$key" "$key" | store -c "\\password $role" 2>/dev/null
        if [[ $role == workspace ]]; then printf '%s' "$key" > "$root/workspace"; fi
      done
      (isolated MIGRATOR_PASSWORD .venv/bin/alembic -n tenants upgrade t007 8<<<"$key")
      unset key
      openssl rand -hex 32 | cut -c1-43 > "$root/bootstrap"
      digest=$(tr -d '\n' < "$root/bootstrap" | sha256sum | cut -d' ' -f1)
      store -v bootstrap="$digest" -c 'SET ROLE migrator' -f - < deploy/personal.sql
    fi
    shop -c 'REVOKE TEMP ON DATABASE shop FROM PUBLIC'
    shop < deploy/observer.sql
    key=$(openssl rand -hex 32)
    printf '%s\n%s\n' "$key" "$key" | shop -c '\password observer' 2>/dev/null
    printf '%s' "$key" > "$root/password"
    unset key
    shop < lab/shop.sql
    touch "$root/ready"
  fi
  if [[ $mode == shop ]]; then
    echo 'Synthetic shop ready. Register an alias in your workspace and follow the connection instructions.'
    exit 0
  fi
  if [[ $(store -c 'SELECT count(*) FROM tenancy.account') == 0 ]]; then
    if [[ $(store -c 'SELECT count(*) FROM tenancy.invitation WHERE organization_id IS NULL AND closed IS NULL AND expires>now()') == 0 ]]; then
      openssl rand -hex 32 | cut -c1-43 > "$root/bootstrap"
      digest=$(tr -d '\n' < "$root/bootstrap" | sha256sum | cut -d' ' -f1)
      store -c "INSERT INTO tenancy.invitation(digest) VALUES ('$digest')"
    fi
    echo "First owner code (private, valid 24 hours): $(cat "$root/bootstrap")"
  fi
  echo 'Visit https://localhost:8444/signup for first use, or https://localhost:8444/ to sign in.'
  openssl x509 -in "$root/web/server.crt" -noout -fingerprint -sha256
  isolated WORKSPACE_PASSWORD 8<<<"$(cat "$root/workspace")" env DIP_PERSONAL=1 DIP_AI_PROVIDER="${DIP_AI_PROVIDER:-}" DIP_AI_KEY_FILE="${DIP_AI_KEY_FILE:-}" .venv/bin/python -m uvicorn \
    dip.tenants:create_app --factory --host 127.0.0.1 --port 8444 --no-access-log --no-proxy-headers \
    --ssl-certfile "$root/web/server.crt" --ssl-keyfile "$root/web/server.key"
  ;;
 attach)
  [[ $mode == local && $# == 2 ]] || { echo 'Use ./dip-workspace attach PROFILE'; exit 2; }
  exec .venv/bin/python -m dip.onboard attach "$root" "$profile"
  ;;
 verify) exec ./dip-agent doctor "$agent" --receiver-tls ;;
 sample)
  ./dip-agent doctor "$agent" --receiver-tls
  exec ./dip-agent run "$agent" --health --sessions --once
  ;;
 pause) exec ./dip-agent uninstall "$agent" ;;
 resume) exec ./dip-agent restore "$agent" ;;
 connect)
  [[ -f "$root/ready" ]] || exit 2
  read -rs -p 'Paste installation token: ' token
  echo
  [[ $token =~ ^[A-Za-z0-9_-]{43}$ ]] || exit 2
  file=$(mktemp "$root/token.XXXXXXXX")
  trap 'rm -f "$file"' EXIT
  printf '%s' "$token" > "$file"
  unset token
  ./dip-agent install "$agent" --host localhost --port 55433 --database shop --endpoint "$endpoint" \
    --target-ca "$root/shop/server.crt" --cloud-ca "$ca" --password-file "$root/password" --token-file "$file"
  ./dip-agent doctor "$agent" --receiver-tls
  ./dip-agent run "$agent" --health --sessions --once
  ;;
 run)
  # The one-shot connection or a previous run may already own this UTC slot.
  if [[ -f "$agent/data/health.json" ]]; then
    echo 'Waiting for the next 15-second sample window.'
    .venv/bin/python -c 'import time; time.sleep(16 - time.time() % 15)'
  fi
  exec ./dip-agent run "$agent" --health --sessions
  ;;
 status) exec ./dip-agent status "$agent" ;;
 order) shop -c 'SET ROLE shopper; SELECT place_order()' ;;
 stop)
  docker stop "$name-shop" >/dev/null
  if [[ $mode == local ]]; then docker stop "$name-store" >/dev/null; fi
  ;;
 *) echo 'Commands: start | discover and attach PROFILE (local only) | verify | sample | pause | resume | connect [shop HTTPS origin] [profile] | run [profile] | order | status [profile] | stop'; exit 2 ;;
esac
