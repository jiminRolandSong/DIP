#!/usr/bin/env bash
# Exercise static delivery and the actual schema without any DB credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
npm run build --prefix web
npm run demo --prefix web
.venv/bin/python -m uvicorn dip.main:app --lifespan off --host 127.0.0.1 --port 8765 --no-access-log &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl --retry 5 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8765/ >/dev/null
kill -0 "$pid"
npm run check --prefix web
npm test --prefix web
