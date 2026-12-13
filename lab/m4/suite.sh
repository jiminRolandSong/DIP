#!/usr/bin/env bash
# All target/store pairs and identities are disposable and private.
set -euo pipefail
cd "$(dirname "$0")/../.."
export COMPOSE_FILE=compose.yaml
export M4_BATCH
M4_BATCH=$(openssl rand -hex 8)
root="measurements/$M4_BATCH"
if [[ ${DIP_BUILD_CA:-} == 1 ]]; then export COMPOSE_FILE=compose.yaml:compose.cloud.yaml; fi
docker compose -p dip-m4-build build migrate
docker tag dip-m4-build-migrate dip-m4-local
bash lab/m4/run.sh smoke 1
pairs=()
for n in {1..5}; do
  bash lab/m4/run.sh pair "$n" &
  pairs+=("$!")
done
sleep 2
python3 lab/m4/resources.py "$root" &
monitor=$!
for pid in "${pairs[@]}"; do wait "$pid"; done
wait "$monitor"
bash lab/m4/run.sh history 1
cases=()
for n in {1..3}; do
  for case in control volume lock; do
    bash lab/m4/run.sh "$case" "$n" &
    cases+=("$!")
    sleep 5
  done
done
bash lab/m4/run.sh sweep 1
for pid in "${cases[@]}"; do wait "$pid"; done
python3 lab/m4/report.py "$root" > "$root/manifest.json"
echo "Review $root/manifest.json"
