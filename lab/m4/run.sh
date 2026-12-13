#!/usr/bin/env bash
# One isolated pair per invocation. Separate Compose secrets and volumes.
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:?control, volume, lock, pair, sweep, smoke or history}
trial=${2:?trial 1-5}
[[ $mode =~ ^(control|volume|lock|pair|history|sweep|smoke)$ && $trial =~ ^[1-5]$ ]]
umask 077
export COMPOSE_PROJECT_NAME=dipm4-$(openssl rand -hex 8)
export COMPOSE_FILE=compose.yaml:compose.pg18.yaml:compose.m4.yaml
export M4_DIR
export M4_UID="$UID"
M4_DIR=$(mktemp -d)
[[ -z ${M4_BATCH:-} || $M4_BATCH =~ ^[0-9a-f]{16}$ ]]
out="measurements/${M4_BATCH:+$M4_BATCH/}$mode-$trial-$COMPOSE_PROJECT_NAME"
mkdir -p "$out"
echo "$out"
dc() { docker compose --profile lab "$@"; }
admin() { dc exec -T target psql -XAt -U postgres -d lab -v ON_ERROR_STOP=1 -c "$1"; }
cleanup(){
  rc=$?
  trap - EXIT
  admin 'REVOKE pg_read_all_stats FROM observer' >/dev/null 2>&1 || true
  if ! dc down -v --timeout 3 >/dev/null 2>&1; then
    echo "Cleanup failed for $COMPOSE_PROJECT_NAME" >&2
    rc=1
  fi
  rm -rf "$M4_DIR"
  echo "$rc" > "$out/exit"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
for role in target_admin store_admin migrator runtime observer workload; do
  openssl rand -hex 32 > "$M4_DIR/$role"
done
git rev-parse HEAD > "$out/commit"
dc up --no-build -d --wait target store
dc run --no-deps --rm -T migrate
if [[ $mode == smoke ]]; then
  reject(){
    if dc run --no-deps --rm -T -e "$1" workload seed >"$out/refusal"; then
      echo "unsafe destination accepted" >&2
      exit 1
    fi
    grep -q '"failure": "ValueError"' "$out/refusal"
    [[ $(admin 'SELECT count(*) FROM synthetic.orders') == 1 ]]
  }
  reject LAB_ID=dipm4-0000000000000000
  reject TARGET_HOST=invalid
  reject DIP_LAB=0
  dc run --no-deps --rm -T workload seed
  [[ $(admin 'SELECT count(*) FROM synthetic.orders') == 100000 ]]
  exit 0
fi
if [[ $mode != history ]]; then admin 'GRANT pg_read_all_stats TO observer'; fi
ids=$(dc ps -q target store)
record(){
  docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}} {{.BlockIO}}' $ids >> "$out/$1.stats"
}
phase(){
  label=$1
  dc run --no-deps --rm -T workload seed >>"$out/$label.runner"
  start=$(( $(date +%s) + 30 ))
  if [[ $mode != pair ]]; then
    start=${M4_START:-$(( (start+89)/60*60 ))}
    [[ $start =~ ^[0-9]{10}$ ]] && ((start % 60 == 0)) || exit 2
  fi
  echo "$start" > "$out/$label.start"
  if [[ $label != off ]]; then
    dc run --no-deps --rm -T sampler "$scenario" "$start" >"$out/$label.polls" &
    sampler=$!
  fi
  dc run --no-deps --rm -T workload "$scenario" "$start" "${offset}" "${duration}" >>"$out/$label.runner" &
  client=$!
  while [[ $mode == pair ]] && kill -0 "$client" 2>/dev/null; do
    sleep 15
    record "$label"
  done
  wait "$client"
  if [[ $label != off ]]; then wait "$sampler"; fi
}
offset=${3:-5}
duration=${4:-35}
if [[ $mode == sweep ]]; then
  dc run --no-deps --rm -T workload seed > "$out/sweep.runner"
  start=$(( $(date +%s) + 60 ))
  dc run --no-deps --rm -T --entrypoint python sampler -m m4.sweep observer "$start" > "$out/sweep.polls" &
  sampler=$!
  dc run --no-deps --rm -T --entrypoint python workload -m m4.sweep workload "$start" >> "$out/sweep.runner"
  wait "$sampler"
elif [[ $mode == pair ]]; then
  scenario=throughput
  if ((trial%2)); then phase off; phase on; else phase on; phase off; fi
elif [[ $mode == history ]]; then
  dc run --no-deps --rm -T history > "$out/history.jsonl"
else
  scenario=$mode
  phase "$mode"
  dc run --no-deps --rm -T --entrypoint python sampler -m m4.review "$mode" "$(cat "$out/$mode.start")" "$offset" "$duration" > "$out/result.jsonl"
fi

# Optional, bounded local inspection after the sampler and client have exited.
if [[ ${M4_REVIEW:-} == 1 && $mode =~ ^(control|volume|lock)$ ]]; then
  export DIP_PORT=0
  dc up --no-deps --no-build -d --wait api
  end=$(( $(cat "$out/$mode.start") + 420 ))
  echo "Review http://$(dc port api 8000)/#end=$end for up to 15 minutes"
  sleep 900
fi
