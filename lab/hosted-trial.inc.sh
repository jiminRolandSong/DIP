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
# Counters from the container's own cgroup, version 1 or 2. Memory includes cache.
usage='cd /sys/fs/cgroup
  if [ -r cpu.stat ]; then
    cpu=$(($(sed -n "s/^usage_usec //p" cpu.stat) * 1000)) memory=$(cat memory.current) own=$(sed -n "s/^anon //p" memory.stat)
  else
    cpu=$(cat cpuacct/cpuacct.usage) memory=$(cat memory/memory.usage_in_bytes) own=$(sed -n "s/^total_rss //p" memory/memory.stat)
  fi
  echo "$cpu,$memory,$own"'
echo 'at,service,cpu_ns,memory,own' >"$out/stats.csv"
started=$(date +%s)
while (($(date +%s) - started < minutes * 60)); do
  sizes >>"$out/sizes.csv"
  for service in target workload agent ingress api; do
    printf '%s,%s,%s\n' "$(date +%s.%N)" "$service" "$(docker exec "$name-$service" sh -c "$usage")"
  done >>"$out/stats.csv"
  sleep 25
done
sizes >>"$out/sizes.csv"
admin -c "SELECT jsonb_build_object('slot', slot, 'payload', payload) FROM tenancy.observation WHERE payload ? 'queries' AND slot >= $started ORDER BY slot" >"$out/samples.jsonl"
docker logs "$name-workload" >"$out/workload.jsonl" 2>/dev/null
cp "$tmp/edge/requests.json" "$out/"
view >"$out/view.json"
.venv/bin/python -m lab.hosted_report "$out" "$schedule"
