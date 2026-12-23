#!/usr/bin/env bash
# Disposable synthetic DB and agent only. Never accept an external destination.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# != 1 || ! $1 =~ ^(postgresql|mysql)$ ]]; then
  echo 'Usage: bash lab/check-site.sh postgresql|mysql' >&2
  exit 2
fi
engine=$1
if [[ ${DOCKER_HOST:-unix://} != unix://* || $(docker context inspect --format '{{.Endpoints.docker.Host}}') != unix://* ]]; then
  echo 'Select a local Linux Docker socket first.' >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo 'Start Docker and enable WSL integration for this distribution.' >&2
  exit 1
fi
[[ $(docker info --format '{{.OSType}}') == linux ]] || exit 1
name=dip-site-$(openssl rand -hex 8)
tmp=$(mktemp -d /tmp/dip-site.XXXXXXXX)
cleanup() {
  docker rm -fv "$name-agent" "$name-db" >/dev/null 2>&1 || true
  docker network rm "$name" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
build=()
if [[ ${DIP_BUILD_CA:-0} == 1 ]]; then
  build+=(--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt)
fi
docker build "${build[@]}" --iidfile "$tmp/image" -f Dockerfile.agent .
docker network create --internal "$name" >/dev/null
mkdir "$tmp/queue" "$tmp/db" "$tmp/agent" "$tmp/init"
for host in target cloud; do
  openssl req -new -x509 -nodes -days 1 -subj "/CN=$host.test" -addext "subjectAltName=DNS:$host.test" \
    -keyout "$tmp/$host.key" -out "$tmp/agent/$host.crt" 2>/dev/null
done
openssl rand -base64 32 | tr '+/' '-_' | tr -d '=' > "$tmp/agent/token"
db=(docker run -d --name "$name-db" --network "$name" --network-alias target.test
  --entrypoint /bin/bash -v "$tmp/db:/run/secrets:ro"
  -v "$tmp/init:/docker-entrypoint-initdb.d:ro")
if [[ $engine == postgresql ]]; then
  port=5432
  for key in observer workload target_admin; do openssl rand -hex 32 > "$tmp/db/$key"; done
  cp "$tmp/db/observer" "$tmp/agent/password"
  cp "$tmp/target.key" "$tmp/db/server.key"
  cp "$tmp/agent/target.crt" "$tmp/db/server.crt"
  install -d -m 755 "$tmp/sql"
  install -m 644 deploy/{preflight,target,statements}.sql "$tmp/sql/"
  install -m 644 lab/target.sh "$tmp/init/init.sh"
  chmod 755 "$tmp/init"
  "${db[@]}" -v "$PWD/lab/bootstrap.sh:/bootstrap.sh:ro" -v "$tmp/sql:/deploy:ro" \
    -e POSTGRES_PASSWORD_FILE=/dev/shm/target_admin \
    postgres:18-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35 \
    /bootstrap.sh -c shared_preload_libraries=pg_stat_statements -c ssl=on \
    -c ssl_key_file=/dev/shm/server.key -c ssl_cert_file=/dev/shm/server.crt >/dev/null
else
  port=3306
  for key in mysql_observer mysql_lab mysql_root; do openssl rand -hex 32 > "$tmp/db/$key"; done
  cp "$tmp/db/mysql_observer" "$tmp/agent/password"
  cp "$tmp/target.key" "$tmp/db/mysql_key"
  cp "$tmp/agent/target.crt" "$tmp/db/mysql_cert"
  install -m 644 lab/mysql-init.sh "$tmp/init/init.sh"
  chmod 755 "$tmp/init"
  "${db[@]}" -v "$PWD/lab/mysql-bootstrap.sh:/bootstrap.sh:ro" \
    -e MYSQL_ROOT_PASSWORD_FILE=/dev/shm/mysql_root -e MYSQL_ROOT_HOST=localhost \
    "$(awk '/image: mysql:8.4@sha256:/ {print $2}' compose.v2.yaml)" /bootstrap.sh >/dev/null
fi
cat > "$tmp/agent/agent.toml" <<CONF
endpoint = "https://cloud.test"
host = "target.test"
engine = "$engine"
port = $port
database = "lab"
CONF
docker run --rm -i --name "$name-agent" --network "$name" --read-only \
  --user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges \
  -v "$tmp/agent:/run/dip:ro" -v "$tmp/queue:/var/lib/dip" \
  --entrypoint python "$(cat "$tmp/image")" - < lab/check_site.py
