#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
name=dip-size-$(openssl rand -hex 8)
docker run --rm --network none -d --name "$name" -e POSTGRES_PASSWORD="$(openssl rand -hex 32)" postgres:16-bookworm >/dev/null
trap 'docker rm -fv "$name" >/dev/null' EXIT
for i in {1..45}; do
  if docker exec "$name" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
.venv/bin/python -m lab.physical_trial | docker exec -i "$name" psql -Xq -v ON_ERROR_STOP=1 -U postgres
