# Opt-in run of one full default schedule. Sourced by hosted.inc.sh.
: "${tmp:?}" "${name:?}" "${demo_id:?}"
minutes=${DIP_TRIAL_MINUTES:-47}
out=${DIP_TRIAL_OUT:-$tmp/trial}
mkdir -p "$out"
sizes() {
  printf '%s,%s,%s,%s\n' "$(date +%s)" \
    "$(root "SELECT pg_database_size('lab')")" \
    "$(root "SELECT coalesce(sum(size),0) FROM pg_ls_waldir()")" \
    "$(admin -c "SELECT count(*)||','||coalesce(sum(pg_column_size(payload)),0)||','||pg_total_relation_size('tenancy.observation') FROM tenancy.observation" | tail -1)"
}
echo 'at,target_bytes,wal_bytes,store_rows,store_payload_bytes,store_table_bytes' >"$out/sizes.csv"
echo 'at,service,cpu_percent,memory' >"$out/stats.csv"
started=$(date +%s)
while (($(date +%s) - started < minutes * 60)); do
  sizes >>"$out/sizes.csv"
  docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' \
    "$name-target" "$name-workload" "$name-agent" "$name-ingress" "$name-api" |
    sed "s/^$name-/$(date +%s),/; s/%//; s: / .*::" >>"$out/stats.csv"
  sleep 25
done
sizes >>"$out/sizes.csv"
admin -c "SELECT jsonb_build_object('slot', slot, 'payload', payload) FROM tenancy.observation WHERE payload ? 'queries' AND slot >= $started ORDER BY slot" >"$out/samples.jsonl"
docker logs "$name-workload" >"$out/workload.jsonl" 2>/dev/null
cp "$tmp/edge/requests.json" "$out/"
view >"$out/view.json"
.venv/bin/python -m lab.hosted_report "$out" "$schedule"
