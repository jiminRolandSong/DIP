# Target, generator and hosted agent, through the ingress lab to the store.
# Real pgbench, real SQL, one Docker host. Sourced by receiver.inc.sh.
: "${tmp:?}" "${name:?}" "${token:?}" "${digest:?}" "${ingress_key:?}"
trap 'echo "Stopped at ${BASH_SOURCE[0]}:$LINENO" >&2' ERR
site="$name-site"
target=dip-demo-target.railway.internal
public=dip-ingress.example.workers.dev
demo_id="dipdemo-$(openssl rand -hex 8)"
trial=${DIP_HOSTED_TRIAL:-0}
target_image=dip-target:${TARGET_TAG:-m23}
schedule=baseline:2,contention:2,idle:1
if [[ $trial == 1 ]]; then schedule=$(.venv/bin/python -c 'from dip.schedule import DEFAULT; print(DEFAULT)'); fi
docker network create --internal "$site" >/dev/null
mkdir -p "$tmp/edge"
cert() {
  openssl req -new -x509 -nodes -days 1 -subj "/CN=$2" -addext "subjectAltName=DNS:$2" \
    -keyout "$1.key" -out "$1.crt" 2>/dev/null
}
cert "$tmp/target" "$target"
cert "$tmp/other" "$target"
chmod 0644 "$tmp/target.crt" # Public, and read by a container user below.
cert "$tmp/edge/edge" "$public"
observer=$(openssl rand -hex 32)
workload=$(openssl rand -hex 32)
seal() { .venv/bin/python -m deploy.hosted verifier <<<"$1"; }
DIP_OBSERVER_VERIFIER=$(seal "$observer")
DIP_WORKLOAD_VERIFIER=$(seal "$workload")
DIP_TARGET_CERT_PEM=$(cat "$tmp/target.crt")
DIP_TARGET_KEY_PEM=$(cat "$tmp/target.key")
export DIP_OBSERVER_VERIFIER DIP_WORKLOAD_VERIFIER DIP_TARGET_CERT_PEM DIP_TARGET_KEY_PEM
fail() { echo "$1" >&2; exit 1; }
start_target() {
  docker run "$@" --network "$site" --memory 512m --cap-drop ALL --security-opt no-new-privileges \
    -e RAILWAY_ENVIRONMENT_NAME="${stage:-staging}" -e RAILWAY_SERVICE_NAME=dip-demo-target \
    -e DIP_DEMO_ID="$demo_id" -e DIP_OBSERVER_VERIFIER -e DIP_WORKLOAD_VERIFIER \
    -e DIP_TARGET_CERT_PEM -e DIP_TARGET_KEY_PEM ${stats:+-e DIP_OBSERVER_STATS="$stats"} "$target_image"
}
if stage=production start_target --rm 2>/dev/null; then fail 'Production target accepted'; fi
if stats=yes start_target --rm 2>/dev/null; then fail 'Ambiguous opt-in accepted'; fi
root() { docker exec "$name-target" psql -XqAt -U postgres -d "${db_name:-lab}" -v ON_ERROR_STOP=1 -c "$1"; }
# The temporary server of the first start has no TCP listener.
ready() {
  for _ in {1..60}; do
    if docker exec "$name-target" pg_isready -q -h 127.0.0.1; then return; fi
    sleep 1
  done
  fail 'Target did not start'
}
# Emit only fixed source and category labels. Never print a match or its line.
check_output() {
  local source=$1 text=$2 value
  for value in "$token" "$digest" "$observer" "$workload"; do
    if [[ $text == *"$value"* ]]; then fail "Unexpected sensitive output ($source, credential)"; fi
  done
  for value in "$demo_id" railway.internal pgbench_accounts demo_row; do
    if [[ $text == *"$value"* ]]; then fail "Unexpected sensitive output ($source, identifier)"; fi
  done
  if [[ $text == *PRIVATE* ]]; then fail "Unexpected sensitive output ($source, key marker)"; fi
}
# ADR 0022: the statistics grant is absent until an operator asks for it.
granted() { root "SELECT pg_has_role('observer','pg_read_all_stats','USAGE'), (SELECT count(*) FROM pg_auth_members WHERE member='observer'::regrole)"; }
start_target -d --name "$name-target" >/dev/null
ready
[[ $(granted) == 'f|0' ]]

# Force a shutdown during a row lock wait on the disposable first target.
# Default PostgreSQL verbosity includes the relation name in FATAL context.
root 'CREATE TABLE demo_row(id int); INSERT INTO demo_row VALUES (1)'
wait_for_session() {
  for _ in {1..40}; do
    if [[ $(root "SELECT count(*) FROM pg_stat_activity WHERE $1") == 1 ]]; then return; fi
    sleep 0.25
  done
  fail 'Could not reproduce shutdown under contention'
}
root 'BEGIN; UPDATE demo_row SET id=2; SELECT pg_sleep(40)' >/dev/null 2>&1 &
holder_pid=$!
wait_for_session "wait_event='PgSleep'"
root 'UPDATE demo_row SET id=3' >/dev/null 2>&1 &
waiter_pid=$!
wait_for_session "wait_event_type='Lock'"
docker stop -t 10 "$name-target" >/dev/null
wait "$holder_pid" || true
wait "$waiter_pid" || true
shutdown_log=$(docker logs "$name-target" 2>&1)
check_output target "$shutdown_log"
[[ $shutdown_log == *FATAL:* ]] || fail 'Expected a shutdown diagnostic'
unset shutdown_log
docker rm -fv "$name-target" >/dev/null
stats=1 start_target -d --name "$name-target" --network-alias "$target" >/dev/null
ready
[[ $(granted) == 't|1' ]]
[[ $(docker exec "$name-target" id -un) == postgres ]]

# Each login over the network, with verified TLS, as a hostile client.
sql() {
  local role=$1 pass=$2
  docker run --rm --network "$site" -v "$tmp/target.crt:/ca.crt:ro" -e PGPASSWORD="$pass" \
    -e PGSSLMODE="${mode:-verify-full}" -e PGSSLROOTCERT=/ca.crt -e PGCONNECT_TIMEOUT=3 \
    --entrypoint psql "$target_image" -XqAt -h "$target" -U "$role" -d "${db_name:-lab}" -v ON_ERROR_STOP=1 -c "$3" 2>/dev/null
}
denied() { if sql "$@" >/dev/null; then fail "Accepted: $1 $3"; fi; }
[[ $(sql observer "$observer" 'SELECT 1') == 1 ]]
mode=disable denied observer "$observer" 'SELECT 1'
db_name=postgres denied observer "$observer" 'SELECT 1'
db_name=postgres denied workload "$workload" 'SELECT 1'
denied observer "$workload" 'SELECT 1'
denied postgres "$observer" 'SELECT 1'
for statement in 'CREATE TABLE x(i int)' 'CREATE TEMP TABLE x(i int)' 'CREATE SCHEMA x' \
  'SELECT * FROM demo.control' 'SET ROLE pg_read_all_stats' 'SELECT pg_stat_statements_reset()'; do
  denied observer "$observer" "SET default_transaction_read_only=off; $statement"
done
for statement in 'UPDATE demo.control SET enabled=true' 'CREATE SCHEMA x' 'CREATE TABLE public.x(i int)' \
  'SET ROLE observer' 'SELECT pg_stat_statements_reset()'; do
  denied workload "$workload" "$statement"
done
echo 'Verified separate logins, TLS only, read-only observer and protected kill switch'

work() {
  local service=$1 id=$2 ca=$3
  shift 3
  WORKLOAD_PASSWORD="$workload" DIP_TARGET_CA_PEM="$(cat "$ca")" docker run --name "$service" --network "$site" \
    --read-only --tmpfs /tmp:mode=1777 --cap-drop ALL --security-opt no-new-privileges --memory 128m \
    -e RAILWAY_ENVIRONMENT_NAME=staging -e RAILWAY_SERVICE_NAME=dip-workload -e DIP_DEMO_ID="$id" \
    -e TARGET_HOST="$target" -e WORKLOAD_PASSWORD -e DIP_TARGET_CA_PEM -e DIP_SCHEDULE="$schedule" "$@" dip-workload:m23
}
untouched() { [[ $(root "SELECT count(*) FROM pg_class WHERE relnamespace='synthetic'::regnamespace") == 0 ]] || fail 'Unexpected write'; }
work "$name-try" "$demo_id" "$tmp/target.crt" --rm | grep '"disabled"' >/dev/null
if work "$name-try" dipdemo-0000000000000000 "$tmp/target.crt" --rm -e DIP_WORKLOAD_ENABLED=1 >"$tmp/refused"; then fail 'Wrong identity accepted'; fi
grep -q 'Unexpected database identity' "$tmp/refused"
if work "$name-try" "$demo_id" "$tmp/target.crt" --rm -e DIP_WORKLOAD_ENABLED=1 -e DATABASE_URL=x >"$tmp/refused"; then fail 'Shared settings accepted'; fi
work "$name-try" "$demo_id" "$tmp/other.crt" -d -e DIP_WORKLOAD_ENABLED=1 >/dev/null
sleep 4
docker logs "$name-try" | grep 'target unavailable' >/dev/null
docker stop -t 10 "$name-try" >/dev/null
[[ $(docker inspect -f '{{.State.ExitCode}}' "$name-try") == 0 ]]
docker rm "$name-try" >/dev/null
untouched
echo 'Verified workload off by default, identity, configuration and certificate refusal without a write'

# The public edge listens on the site bridge, so the agent leaves only that way.
bridge=$(docker network inspect -f '{{(index .IPAM.Config 0).Gateway}}' "$site")
edge_up() {
  local ip
  ip=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$name-in\").IPAddress}}" "$name-ingress")
  rm -f "$tmp/edge/port"
  TARGET="$ip" INGRESS_KEY="$ingress_key" EDGE_DIR="$tmp/edge" EDGE_BIND="$bridge" EDGE_PORT="${edge_port:-0}" \
    EDGE_FAULT="${1:-}" node worker/test/edge.mjs >"$tmp/edge/log" 2>&1 &
  edge_pid=$!
  for _ in {1..60}; do
    if [[ -s $tmp/edge/port ]]; then break; fi
    sleep 0.5
  done
  edge_port=$(cat "$tmp/edge/port")
}
edge_down() {
  kill "$edge_pid" 2>/dev/null || true
  wait "$edge_pid" 2>/dev/null || true
}
docker rm -f "$name-ingress" >/dev/null
ingress "$DIP_RECEIVER_CERT_PEM" -e DIP_SCHEDULE="$schedule" "${stub[@]}"
edge_up
docker volume create "$name-spool" >/dev/null
agent() {
  local service=$1 db_ca=$2 cloud_ca=$3
  shift 3
  # Docker mounts this volume as root, like Railway. dip.hosted must leave root.
  OBSERVER_PASSWORD="$observer" DIP_AGENT_TOKEN="$token" DIP_TARGET_CA_PEM="$(cat "$db_ca")" DIP_CLOUD_CA_PEM="$(cat "$cloud_ca")" \
    docker run --name "$service" --network "$site" --add-host "$public:$bridge" --user 0 --memory 128m \
    --read-only --tmpfs /tmp:mode=1777 --cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add SETUID --cap-add SETGID \
    --security-opt no-new-privileges -v "${volume:-$name-spool}:/var/lib/dip" \
    -e RAILWAY_ENVIRONMENT_NAME=staging -e RAILWAY_SERVICE_NAME=dip-agent -e RAILWAY_VOLUME_MOUNT_PATH=/var/lib/dip \
    -e DIP_ENDPOINT="https://$public:$edge_port" -e TARGET_HOST="$target" \
    -e OBSERVER_PASSWORD -e DIP_AGENT_TOKEN -e DIP_TARGET_CA_PEM -e DIP_CLOUD_CA_PEM "$@"
}
stored() { admin -c "SELECT count(*) FROM tenancy.observation WHERE payload ? 'queries'"; }
view() { curl -fs --noproxy '*' --cacert "$tmp/edge/edge.crt" --resolve "$public:$edge_port:$bridge" "https://$public:$edge_port/live.json"; }
state() { docker exec -u 10001 "$name-agent" python -m dip.hosted --health || true; }
until_true() {
  local seconds=$1
  shift
  for ((i = 0; i < seconds; i += 2)); do
    if "$@"; then return; fi
    sleep 2
  done
  fail "Timed out: $*"
}
seen() { view | .venv/bin/python -c "import json,sys; v=json.load(sys.stdin); p=v['points']; sys.exit(not ($1))" 2>/dev/null; }
queue() { state | .venv/bin/python -c "import json,sys; s=json.load(sys.stdin); sys.exit(not ($1))" 2>/dev/null; }

# An unrelated cloud certificate, then an unrelated database certificate.
docker volume create "$name-scrap" >/dev/null
before=$(stored)
if volume="$name-scrap" agent "$name-try" "$tmp/target.crt" "$tmp/other.crt" --rm dip-hosted:m23 python -m dip.hosted --once >/dev/null; then fail 'Untrusted cloud accepted'; fi
[[ $(stored) == "$before" ]]
docker volume rm "$name-scrap" >/dev/null
work "$name-workload" "$demo_id" "$tmp/target.crt" -d -e DIP_WORKLOAD_ENABLED=1 >/dev/null
agent "$name-agent" "$tmp/target.crt" "$tmp/edge/edge.crt" -d dip-hosted:m23 >/dev/null
until_true 60 seen 'v["heartbeat"] is not None and any(q[3] is not None for q in p)'
[[ $(docker exec "$name-agent" stat -c %u:%g:%a /var/lib/dip) == 10001:10001:700 ]]
[[ $(docker exec "$name-agent" sh -c 'grep -E "^(Uid|Groups|CapEff):" /proc/1/status | tr -s "\t " " "' | tr '\n' ';') == 'Uid: 10001 10001 10001 10001;Groups: ;CapEff: 0000000000000000;' ]]
echo 'Verified accepted rates in the live view and an unprivileged agent on a root-mounted volume'

hosted_logs() {
  local service text
  for service in target workload agent; do
    text=$(docker logs "$name-$service" 2>&1) || fail "Cannot read $service logs"
    check_output "$service" "$text"
  done
  text=$(cat "$tmp/view.json") || fail "Cannot read view"
  check_output view "$text"
  text=$(cat "$tmp/edge/log") || fail "Cannot read edge log"
  check_output edge "$text"
}
if [[ $trial == 1 ]]; then
  source lab/hosted-trial.inc.sh
  view >"$tmp/view.json"
  hosted_logs
  return
fi

until_true 330 seen 'any((q[2] or 0) >= 1 for q in p)'
# Longer than the whole contention phase plus one sampling interval.
until_true 200 seen 'p[-1][2] == 0 and p[-1][3] is not None'
echo 'Verified sampled lock waits under real contention, then recovery'

# The kill switch needs no deployment. A single administrator statement.
sessions() { root "SELECT count(*) FROM pg_stat_activity WHERE application_name='dip-workload'"; }
busy() { [[ $(sessions) -gt 0 ]]; }
calm() { [[ $(sessions) == 0 ]]; }
until_true 120 busy
root 'UPDATE demo.control SET enabled=false'
until_true 6 calm
sleep 5
calm
docker logs "$name-workload" | grep 'kill switch' >/dev/null
root 'UPDATE demo.control SET enabled=true'
until_true 120 busy

# A target restart changes the counter epoch. No rate may span it.
docker restart -t 10 "$name-target" >/dev/null
ready
until_true 90 seen 'v["agent"][0]=="available" and p[-1][3] is not None and any(q[3] is None for q in p[1:])'
until_true 150 busy
echo 'Verified kill switch, database restart and generator recovery'

# Provider error page, then a full outage across an agent crash.
edge_down
edge_up fault
sleep 20
[[ $(docker inspect -f '{{.State.Running}}' "$name-agent") == true ]] || fail 'Agent retired on a foreign 403'
edge_down
until_true 60 queue 's["queued"] >= 2 and s["alive"]'
kept=$(state)
before=$(stored)
docker kill -s KILL "$name-agent" >/dev/null
docker start "$name-agent" >/dev/null
edge_up
# The store keeps one sample per 15-second slot. A crash and restart inside one
# slot can produce a second, which the store refuses and the agent counts.
until_true 150 queue 's["queued"]==0 and s["dropped"]<=1 and (s["delivered_seconds"] or 99) < 30'
(( $(stored) >= before + 2 )) || fail 'Queued samples were lost'
[[ $(admin -c "SELECT count(*)=count(DISTINCT slot) AND count(*)=count(DISTINCT event_id) FROM tenancy.observation") == t ]]
echo "Verified queue recovery after an outage and a crash. Before: $kept"

# Without the statistics grant the agent says so and keeps the safe metrics.
root 'REVOKE pg_read_all_stats FROM observer'
until_true 60 seen 'p[-1][1] is None and p[-1][2] is None and p[-1][3] is not None'
root 'GRANT pg_read_all_stats TO observer WITH INHERIT TRUE, SET FALSE'
until_true 60 seen 'p[-1][1] is not None and p[-1][2] is not None'
echo 'Verified revoking the statistics grant, the honest restricted view and the way back'

docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' "$name-target" "$name-workload" "$name-agent" "$name-ingress" "$name-api" | sed "s/$name-//"
view >"$tmp/view.json"
docker stop -t 20 "$name-workload" >/dev/null
[[ $(docker inspect -f '{{.State.ExitCode}}' "$name-workload") == 0 ]]
calm
docker stop -t 20 "$name-agent" >/dev/null
[[ $(docker inspect -f '{{.State.ExitCode}}' "$name-agent") == 0 ]]
docker start "$name-agent" >/dev/null
until_true 60 queue 's["alive"] and s["delivered_seconds"] is not None and s["delivered_seconds"] < 30'
hosted_logs
echo 'Verified clean shutdown, restart and output without secrets, names or SQL'
