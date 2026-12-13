#!/usr/bin/env bash
# Only interrupt services in a new, randomly named synthetic project.
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="dip-ops-$(openssl rand -hex 8)"
export DIP_PORT=0 DIP_GRAFANA_PORT=0
export COMPOSE_FILE=compose.yaml:compose.pg18.yaml:compose.monitoring.yaml
if [[ ${DIP_BUILD_CA:-} == 1 ]]; then export COMPOSE_FILE="$COMPOSE_FILE:compose.cloud.yaml"; fi
sh lab/secrets.sh
trap 'docker compose down --volumes --timeout 5' EXIT
docker compose up --build -d --wait
docker compose exec -T prometheus promtool check config /etc/prometheus/prometheus.yml
address=$(docker compose port grafana 3000)
check() { python3 lab/monitoring.py "$address" "$1"; }
check ready
docker compose stop target
check stale
docker compose start target
check recovered
docker compose stop api
check down
docker compose start api
check ready
