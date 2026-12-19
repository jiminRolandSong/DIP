# Sourced inside the disposable resume lab, after TLS bootstrap.
(
  set -eu
  export DIP_CLOUD=1
  unset TARGET_ADMIN_PASSWORD STORE_ADMIN_PASSWORD POSTGRES_PASSWORD
  (
    unset OBSERVER_PASSWORD RUNTIME_PASSWORD TARGET_HOST TARGET_PORT
    uv run python -m dip.release
    uv run alembic downgrade 0003
    if uv run python -m dip.release; then exit 1; fi
    uv run python -m dip.release --apply
    uv run python -m dip.release
  )
  unset MIGRATOR_PASSWORD
  export DIP_DASHBOARD_HOST=localhost
  export DIP_TEST_KEY=$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '=')
  export DIP_DASHBOARD_SHA256=$(printf %s "$DIP_TEST_KEY"|sha256sum|cut -d' ' -f1)
  env -u DIP_TEST_KEY .venv/bin/python -m uvicorn dip.main:app --host 127.0.0.1 --port 8443 \
    --ssl-certfile "$tmp/server.crt" --ssl-keyfile "$tmp/server.key" --no-access-log --no-proxy-headers &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  curl --cacert "$tmp/server.crt" --retry 10 --retry-all-errors --retry-delay 1 -fsS https://localhost:8443/api/v1/ready
  kill -0 "$pid"
  env -u OBSERVER_PASSWORD -u RUNTIME_PASSWORD node web/portal-check.cjs
)
