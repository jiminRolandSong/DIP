# Sourced only in the disposable TLS cluster, with no real data.
(
  set -eu
  export DIP_CLOUD=1
  agent_port=$TARGET_PORT
  agent_observer=$OBSERVER_PASSWORD
  fixture_migrator=$MIGRATOR_PASSWORD
  unset OBSERVER_PASSWORD RUNTIME_PASSWORD TARGET_HOST TARGET_PORT TARGET_ADMIN_PASSWORD STORE_ADMIN_PASSWORD POSTGRES_PASSWORD
  query telemetry 'CREATE ROLE workspace LOGIN; GRANT CONNECT ON DATABASE telemetry TO workspace; CREATE SCHEMA tenancy AUTHORIZATION migrator'
  uv run alembic -n tenants upgrade head
  uv run alembic -n tenants upgrade head
  [[ $(query telemetry 'SELECT version_num FROM alembic_version') == 0004 ]]
  unset MIGRATOR_PASSWORD
  export WORKSPACE_PASSWORD=$(openssl rand -hex 32)
  printf '%s\n%s\n' "$WORKSPACE_PASSWORD" "$WORKSPACE_PASSWORD" |
    docker exec -i "$name-telemetry" psql -X -U postgres -d telemetry -v ON_ERROR_STOP=1 -c '\password workspace'
  .venv/bin/python -m uvicorn dip.tenants:create_app --factory --host 127.0.0.1 --port 8444 \
    --ssl-certfile "$tmp/server.crt" --ssl-keyfile "$tmp/server.key" --no-access-log --no-proxy-headers &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  unset WORKSPACE_PASSWORD
  curl --cacert "$tmp/server.crt" --retry 8 --retry-all-errors --retry-delay 1 -fsS https://localhost:8444/ >/dev/null
  kill -0 "$pid"
  if [[ ${DIP_ENROLL_DEMO:-0} == 1 ]]; then
    openssl x509 -in "$tmp/server.crt" -noout -fingerprint -sha256
    unset STORE_HOST STORE_PORT fixture_migrator
    OBSERVER_PASSWORD="$agent_observer" TARGET_HOST=localhost TARGET_PORT="$agent_port" .venv/bin/python -m lab.enroll
    exit 0
  fi
  node web/tenants-check.cjs
  [[ $(query telemetry 'SELECT count(*) FROM tenancy.organization') == 2 ]]
  [[ $(query telemetry "SELECT count(*) FROM tenancy.account WHERE password_hash LIKE '\$argon2id\$%'") == 2 ]]
  for table in public.sample public.target tenancy.organization tenancy.account tenancy.session tenancy.installation tenancy.counter_sample tenancy.stream tenancy.observation tenancy.notice tenancy.incident tenancy.policy_log; do
    [[ $(query telemetry "SELECT has_table_privilege('workspace','$table','SELECT,INSERT,UPDATE,DELETE')") == f ]]
  done
  source lab/mysql-agent.sh
  DIP_FIXTURE_ROOT="$tmp" MIGRATOR_PASSWORD="$fixture_migrator" OBSERVER_PASSWORD="$agent_observer" TARGET_HOST=localhost TARGET_PORT="$agent_port" .venv/bin/python -m lab.check_agent
  if [[ ${DIP_REMOTE_TEST:-0} == 1 ]]; then source lab/remote.sh; fi
  query telemetry "UPDATE tenancy.session SET expires=now()-interval '1 second'"
  [[ $(query telemetry "SELECT count(*) FROM tenancy.session s CROSS JOIN LATERAL tenancy.identity(s.digest)") == 0 ]]
)
