# Sourced by lab/remote.sh only. Reuse its ephemeral credentials and teardown.
case "$DIP_TRIAL" in
  smoke) normal=45; outage=75 ;;
  full) normal=600; outage=300 ;;
  *) echo 'Choose smoke or full' >&2; exit 2 ;;
esac
create_site() {
  local site=$1 container=$2
  docker create --name "$name-$container" "${options[@]}" --network "$name-$site" \
    -v "$tmp/$site:/run/dip:ro" -v "$tmp/queue-$site:/var/lib/dip" "$image" >/dev/null
  if [[ $3 == connected ]]; then
    docker network connect "$name-uplink-$site" "$name-$container"
  fi
}
wait_until() {
  local remaining=$(($1 - $(date +%s)))
  if ((remaining > 0)); then sleep "$remaining"; fi
}
# Container creation can take several seconds on a copy-based Docker driver.
# Prepare replacements before starting the clock, but never run two writers.
create_site a live-a connected
create_site b live-b connected
create_site a replacement disconnected
docker create --name "$name-ack" "${options[@]}" --network "$name-uplink-a" --entrypoint python \
  -v "$tmp/a:/run/dip:ro" -v "$tmp/queue-a:/var/lib/dip:ro" \
  -v "$PWD/lab/trial/ack.py:/app/ack.py:ro" "$image" /app/ack.py >/dev/null
# Leave a clean slot after the preceding one-shot tests.
start=$(( ($(date +%s) / 15 + 1) * 15 ))
wait_until "$((start+2))"
echo "M22 $DIP_TRIAL: continuous collection on both networks"
docker start "$name-live-a" "$name-live-b" >/dev/null
.venv/bin/python -m lab.trial.topology "$name"
cut=$((start+normal))
wait_until "$cut"
docker network disconnect "$name-uplink-a" "$name-live-a"
echo 'Site A offline, site B remains connected'
wait_until "$((cut+42))"
docker rm -fv "$name-live-a" >/dev/null
.venv/bin/python -m lab.trial.verify snapshot "$tmp"
wait_until "$((cut+46))"
docker start "$name-replacement" >/dev/null
echo 'Replaced A while disconnected'
wait_until "$((cut+outage-2))"
.venv/bin/python -m lab.trial.verify pending "$tmp"
query telemetry "SELECT tenancy.evaluate()" >/dev/null
[[ $(query telemetry "SELECT count(*) FROM tenancy.incident c JOIN tenancy.installation i ON c.source=i.id
  WHERE i.label='remote-a' AND c.opened>=to_timestamp($cut) AND c.rule='signal' AND c.closed IS NULL") == 1 ]]
wait_until "$((cut+outage))"
# Deliver one queued event without deleting it locally. The real agent will retry.
docker start "$name-ack" >/dev/null
[[ $(docker wait "$name-ack") == 0 ]]
docker network connect "$name-uplink-a" "$name-replacement"
echo 'Reconnected A, waiting for heartbeat recovery and queue drain'
recovered=false
for attempt in {1..105}; do
  sleep 3
  # Take a snapshot between polls so that a new sample cannot race the report.
  phase=$(( $(date +%s) % 15 ))
  if ((phase >= 7 && phase <= 11)) && .venv/bin/python -m lab.trial.verify drained "$tmp"; then
    [[ $(query telemetry "SELECT count(*) FROM tenancy.stream s JOIN tenancy.installation i ON s.source=i.id
      WHERE i.label IN ('remote-a','remote-b') AND beats=2 AND now()-beat_at < interval '20 seconds'") == 2 ]] && { recovered=true; break; }
  fi
done
if [[ $recovered != true ]]; then echo 'Recovery deadline exceeded' >&2; exit 1; fi
query telemetry "SELECT tenancy.evaluate()" >/dev/null
[[ $(query telemetry "SELECT count(*) FROM tenancy.incident c JOIN tenancy.installation i ON c.source=i.id
  WHERE i.label IN ('remote-a','remote-b') AND c.opened>=to_timestamp($start) AND (i.label='remote-b' OR c.closed IS NULL)") == 0 ]]
end=$(( $(date +%s)/15*15 ))
query telemetry "SELECT i.label,slot,event_id,payload->>'status',extract(epoch from received)::bigint
  FROM tenancy.observation o JOIN tenancy.installation i ON o.source=i.id
  WHERE i.label IN ('remote-a','remote-b') AND slot >= $start AND slot < $end ORDER BY slot" > "$tmp/history"
.venv/bin/python -m lab.trial.verify report "$tmp" "$DIP_TRIAL" "$start" "$end"
docker rm -fv "$name-replacement" "$name-live-b" "$name-ack" >/dev/null
