# Sourced only from the disposable remote lab, after the offline agent check.
export STAGE_ROOT="$tmp" STAGE_LAB="$name" STAGE_IMAGE="$image"
export STAGE_UID="$(id -u)" STAGE_GID="$(id -g)"
stage=(docker compose -p "$name-stage" -f deploy/staging/compose.yaml)
mkdir "$tmp/edge"
cp "$tmp/cloud/server."{key,crt} "$tmp/edge/"
openssl req -new -x509 -nodes -days 1 -subj /CN=receiver.test -addext subjectAltName=DNS:receiver.test \
  -keyout "$tmp/backend/server.key" -out "$tmp/backend/server.crt" 2>/dev/null
cp "$tmp/server.crt" "$tmp/backend/store.crt"
cp "$tmp/backend/server.crt" "$tmp/edge/receiver.crt"
"${stage[@]}" up -d
for service in receiver gateway; do
  id=$("${stage[@]}" ps -q "$service")
  [[ -n $id && $(docker inspect -f '{{len .HostConfig.PortBindings}}' "$id") == 0 ]]
done
probe_gateway() {
  docker run --rm -i "${options[@]}" --network "$name-uplink-a" --entrypoint python \
    -v "$tmp/cloud/server.crt:/edge.crt:ro" "$image" - "$1" < lab/check_gateway.py
}
probe_gateway trusted || { "${stage[@]}" logs --tail 10 receiver; exit 1; }
cp "$tmp/server.crt" "$tmp/edge/receiver.crt"
"${stage[@]}" restart gateway
probe_gateway untrusted
cp "$tmp/backend/server.crt" "$tmp/edge/receiver.crt"
"${stage[@]}" restart gateway
probe_gateway trusted || { "${stage[@]}" logs --tail 10 receiver; exit 1; }
echo 'Private staging gateway and upstream certificate checks passed'
