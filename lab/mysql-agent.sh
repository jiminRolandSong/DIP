# Sourced by the disposable tenant test. Reuse the lab's loopback certificate.
mkdir "$tmp/mysql"
for key in mysql_root mysql_observer mysql_lab; do
  openssl rand -hex 32 > "$tmp/mysql/$key"
done
cp "$tmp/server.crt" "$tmp/mysql/mysql_cert"
cp "$tmp/server.key" "$tmp/mysql/mysql_key"
image=$(awk '/image: mysql:8.4@sha256:/ {print $2}' compose.v2.yaml)
socket=()
if [[ -n ${DIP_STANDARD_DIR:-} ]]; then
  openssl rand -hex 32 > "$tmp/mysql/mysql_benchmark"
  docker volume create "$name-socket" >/dev/null
  socket=(-v "$name-socket:/var/run/mysqld")
fi
docker create "${socket[@]}" --name "$name-mysql" --entrypoint /bin/bash \
  -e MYSQL_ROOT_PASSWORD_FILE=/dev/shm/mysql_root -e MYSQL_ROOT_HOST=localhost \
  -p 127.0.0.1::3306 "$image" /bootstrap.sh >/dev/null
docker cp "$tmp/mysql" "$name-mysql:/run/secrets"
docker cp lab/mysql-bootstrap.sh "$name-mysql:/bootstrap.sh"
install -m 644 lab/mysql-init.sh "$tmp/init.sh"
docker cp "$tmp/init.sh" "$name-mysql:/docker-entrypoint-initdb.d/init.sh"
if [[ -n ${DIP_STANDARD_DIR:-} ]]; then
  cat > "$tmp/standard.sh" <<'INIT'
docker_process_sql <<< "CREATE USER 'benchmark'@'localhost' IDENTIFIED BY '$(cat /dev/shm/mysql_benchmark)';
GRANT CREATE, INDEX, SELECT, INSERT ON lab.* TO 'benchmark'@'localhost';"
INIT
  chmod 644 "$tmp/standard.sh"
  docker cp "$tmp/standard.sh" "$name-mysql:/docker-entrypoint-initdb.d/standard.sh"
fi
docker start "$name-mysql" >/dev/null
for attempt in {1..90}; do
  if docker exec "$name-mysql" mysqladmin -h 127.0.0.1 ping >/dev/null 2>&1; then break; fi
  sleep 1
done
mysql_port=$(docker port "$name-mysql" 3306/tcp)
export LAB_MYSQL_PORT=${mysql_port##*:}
export LAB_MYSQL_SECRET="$tmp/mysql/mysql_observer"
