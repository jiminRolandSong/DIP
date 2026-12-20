# Only run inside lab/remote.sh after both agents have delivered a sample.
[[ $name =~ ^dip-resume-[a-f0-9]{12}$ ]]
echo "f13ffa8fdd56fd8e6c8d16d4081a3fbd3114bcd0aae4256c43205169cd9d1449  $DIP_STANDARD_DIR/iris.csv" | sha256sum -c -
query lab 'ALTER ROLE workload LOGIN; GRANT CONNECT ON DATABASE lab TO workload; CREATE SCHEMA bench AUTHORIZATION workload; ALTER ROLE workload SET search_path=bench'
pg=(docker exec -i -u postgres "$name-lab")
"${pg[@]}" pgbench --version
"${pg[@]}" pgbench -U workload -i -s 1 lab
"${pg[@]}" psql -X -v ON_ERROR_STOP=1 -U workload -d lab -c 'CREATE TABLE iris (sl real, sw real, pl real, pw real, species integer)'
tail -n +2 "$DIP_STANDARD_DIR/iris.csv" | "${pg[@]}" psql -X -v ON_ERROR_STOP=1 -U workload -d lab -c 'COPY iris FROM STDIN WITH (FORMAT csv)'
[[ $(query lab 'SELECT count(*) FROM bench.iris') == 150 ]]
printf '%s\n' 'SELECT species,avg(pl),avg(pw) FROM iris GROUP BY species;' | "${pg[@]}" sh -c 'cat >/tmp/iris.sql'
printf 'mysql-password=%s\n' "$(cat "$tmp/mysql/mysql_benchmark")" >"$tmp/bench.cnf"
sys=(docker run --rm --network none -v "$name-socket:/socket:ro" --read-only --cap-drop ALL --user "$(id -u):$(id -g)"
  -v "$tmp/bench.cnf:/bench.cnf:ro" dip-sysbench:m21 --config-file=/bench.cnf
  --mysql-host=localhost --mysql-socket=/socket/mysqld.sock --mysql-user=benchmark --mysql-db=lab
  --db-ps-mode=disable --tables=1 --table-size=10000 --threads=2 --time=12 --rand-seed=42 oltp_read_only)
"${sys[@]}" prepare 2>&1 | tee "$tmp/prepare.log"
if grep -q FATAL "$tmp/prepare.log"; then exit 1; fi
latest_commits() {
  query telemetry "SELECT payload->>'commits' FROM tenancy.observation o JOIN tenancy.installation i ON o.source=i.id WHERE i.label='remote-$1' ORDER BY slot DESC LIMIT 1"
}
pg_start=$(latest_commits a)
my_start=$(latest_commits b)
"${pg[@]}" pgbench -U workload -S -n -T 12 -c 2 --random-seed=42 lab | tee "$DIP_STANDARD_DIR/pgbench"
sleep 4  # Ensure a fresh 15-second slot even on fast hosts.
run_agent a 0 --once
"${pg[@]}" pgbench -U workload -n -f /tmp/iris.sql -T 12 -c 2 --random-seed=42 lab | tee "$DIP_STANDARD_DIR/iris"
"${sys[@]}" run 2>&1 | tee "$DIP_STANDARD_DIR/sysbench"
run_agent a 0 --once
run_agent b 0 --once
pg_delta=$(( $(latest_commits a) - pg_start ))
my_delta=$(( $(latest_commits b) - my_start ))
echo "Agent deltas PG=$pg_delta MySQL=$my_delta"
(( pg_delta > 0 && my_delta > 0 ))
uv run python -m lab.standard.report "$DIP_STANDARD_DIR" "$pg_delta" "$my_delta"
