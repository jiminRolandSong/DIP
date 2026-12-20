# Only sourced inside the disposable tenant test. No published ports.
(
  set -euo pipefail
  image=${DIP_REMOTE_IMAGE:-dip-agent:m19}
  previous=${DIP_PREVIOUS_IMAGE:-$image}
  stage=()
  cleanup_remote() {
    if (( ${#stage[@]} )); then "${stage[@]}" down || echo "Stage cleanup failed" >&2; fi
    docker rm -fv "$name-agent" "$name-live-a" "$name-live-b" "$name-ack" "$name-replacement" "$name-receiver" >/dev/null 2>&1 || true
    docker network disconnect "$name-a" "$name-lab" || true
    docker network disconnect "$name-b" "$name-mysql" || true
    docker network disconnect "$name-store" "$name-telemetry" || true
    for net in a b uplink-a uplink-b store; do
      docker network rm "$name-$net" >/dev/null || true
    done
  }
  trap cleanup_remote EXIT
  for net in a b uplink-a uplink-b store; do
    docker network create --internal "$name-$net" >/dev/null
  done
  docker network connect --alias target.test "$name-a" "$name-lab"
  docker network connect --alias target.test "$name-b" "$name-mysql"
  docker network connect --alias store.test "$name-store" "$name-telemetry"
  query telemetry 'CREATE ROLE receiver LOGIN; GRANT CONNECT ON DATABASE telemetry TO receiver;
    GRANT USAGE ON SCHEMA tenancy TO receiver;
    GRANT EXECUTE ON FUNCTION tenancy.remote_push(text,boolean,jsonb) TO receiver'
  [[ $(query telemetry "SELECT has_function_privilege('receiver','tenancy.push(text,boolean,jsonb)','execute')
    OR has_table_privilege('receiver','tenancy.observation','select,insert')") == f ]]
  export RECEIVER_PASSWORD=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$RECEIVER_PASSWORD" "$RECEIVER_PASSWORD" |
    docker exec -i "$name-telemetry" psql -X -U postgres -d telemetry -v ON_ERROR_STOP=1 -c '\password receiver'
  mkdir "$tmp/cloud"
  openssl req -new -x509 -nodes -days 1 -subj /CN=ingest.test -addext subjectAltName=DNS:ingest.test \
    -keyout "$tmp/cloud/server.key" -out "$tmp/cloud/server.crt" 2>/dev/null
  cp "$tmp/server.crt" "$tmp/cloud/store.crt"
  # Synthetic fixtures use the checkout user's UID to read private bind mounts.
  options=(--user "$(id -u):$(id -g)" --read-only --cap-drop ALL --security-opt no-new-privileges)
  if [[ ${DIP_STAGE_TEST:-0} == 1 ]]; then
    [[ -z ${DIP_TRIAL:-} && -z ${DIP_STANDARD_DIR:-} ]] || exit 2
    mkdir "$tmp/backend"
    printf %s "$RECEIVER_PASSWORD" > "$tmp/backend/password"
  else
    docker create --name "$name-receiver" "${options[@]}" --network "$name-store" \
      -v "$tmp/cloud:/tls:ro" -e DIP_CA_FILE=/tls/store.crt -e STORE_HOST=store.test \
      -e RECEIVER_PASSWORD -e DIP_CLOUD=1 -e DIP_RECEIVER_ORIGIN=https://ingest.test:9443 \
      --entrypoint uvicorn "$image" dip.receiver:create_app --factory --host 0.0.0.0 --port 9443 \
      --ssl-certfile /tls/server.crt --ssl-keyfile /tls/server.key --no-access-log --no-proxy-headers >/dev/null
  fi
  unset RECEIVER_PASSWORD
  for site in a b; do
    if [[ ${DIP_STAGE_TEST:-0} != 1 ]]; then
      docker network connect --alias ingest.test "$name-uplink-$site" "$name-receiver"
    fi
    mkdir "$tmp/queue-$site"
    cp "$tmp/cloud/server.crt" "$tmp/$site/cloud.crt"
    cp "$tmp/server.crt" "$tmp/$site/target.crt"
  done
  printf %s "$agent_observer" > "$tmp/a/password"
  cp "$tmp/mysql/mysql_observer" "$tmp/b/password"
  for site in a b; do
    engine=postgresql port=5432
    if [[ $site == b ]]; then engine=mysql port=3306; fi
    cat > "$tmp/$site/agent.toml" <<CONF
endpoint = "https://ingest.test:9443"
host = "target.test"
engine = "$engine"
port = $port
database = "lab"
CONF
  done
  run_agent() {
    local site=$1 expected=$2 result output
    docker create --name "$name-agent" "${options[@]}" --network "$name-$site" \
      -v "$tmp/$site:/run/dip:ro" -v "$tmp/queue-$site:/var/lib/dip" "${4:-$image}" "$3" >/dev/null
    docker network connect "$name-uplink-$site" "$name-agent"
    docker start "$name-agent" >/dev/null
    result=$(docker wait "$name-agent")
    echo "Agent $site returned $result, expected $expected"
    output=$(docker logs "$name-agent" 2>&1)
    if [[ -n ${5:-} ]]; then
      grep -Fxq "Agent delivery status $5" <<< "$output"
    fi
    docker rm -v "$name-agent" >/dev/null
    [[ $result == "$expected" ]]
  }
  run_agent a 0 --check
  # Receiver offline. Replace the container and retain its immutable event.
  run_agent a 1 --once "$previous" 503
  pending=$(uv run python -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("select id from packet").fetchone()[0])' "$tmp/queue-a/queue.sqlite")
  [[ $pending =~ ^[a-f0-9-]{36}$ ]]
  if [[ ${DIP_STAGE_TEST:-0} == 1 ]]; then
    source lab/staging.sh
  else
    docker start "$name-receiver" >/dev/null
  fi
  # A valid but unrelated CA must not authenticate the cloud.
  cp "$tmp/server.crt" "$tmp/b/cloud.crt"
  run_agent b 1 --once "$image" 503
  [[ $(query telemetry "SELECT count(*) FROM tenancy.stream s JOIN tenancy.installation i ON s.source=i.id WHERE i.label='remote-b'") == 0 ]]
  cp "$tmp/cloud/server.crt" "$tmp/b/cloud.crt"
  sleep 16
  run_agent a 0 --once
  [[ $(query telemetry "SELECT count(*) FROM tenancy.observation WHERE event_id='$pending' AND payload->>'status'='available'") == 1 ]]
  run_agent b 0 --once
  [[ $(query telemetry "SELECT count(*) FROM tenancy.observation o JOIN tenancy.installation i ON i.id=o.source WHERE i.label='remote-b' AND payload->>'status'='available'") == 2 ]]
  # Fill just one organization's sample budget while keeping heartbeats independent.
  query telemetry "UPDATE tenancy.ingress_budget b SET used=1200,minute=floor(extract(epoch FROM now())/60)+1
    FROM tenancy.installation i WHERE i.organization_id=b.organization_id AND NOT heartbeat AND i.label='remote-a'"
  sleep 16
  run_agent a 1 --once "$image" 429
  cp "$tmp/cloud/server.crt" "$tmp/b/target.crt"
  run_agent b 1 --once
  [[ $(query telemetry "SELECT payload->>'status' FROM tenancy.observation o JOIN tenancy.installation i ON i.id=o.source WHERE i.label='remote-b' ORDER BY slot DESC LIMIT 1") == unavailable ]]
  # Reopen the candidate queue with the previous image after lifting the limit.
  query telemetry "UPDATE tenancy.ingress_budget SET used=0 WHERE NOT heartbeat"
  cp "$tmp/server.crt" "$tmp/b/target.crt"
  sleep 16
  run_agent a 0 --once "$previous"
  run_agent b 0 --once
  [[ $(query telemetry "SELECT count(*) FROM tenancy.observation o JOIN tenancy.installation i ON i.id=o.source WHERE i.label='remote-a' AND payload->>'status'='available'") == 4 ]]
  if [[ -n ${DIP_TRIAL:-} ]]; then source lab/trial/run.sh; fi
  if [[ -n ${DIP_STANDARD_DIR:-} ]]; then source lab/standard/load.sh; fi
  query telemetry "UPDATE tenancy.installation SET revoked_at=now() WHERE label='remote-a'"
  run_agent a 1 --once "$image" 401
  echo 'Remote profiles, TLS rejection, container replacement and quota isolation verified'
)
