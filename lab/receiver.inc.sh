# Sourced by check-managed.sh with disposable DB and cleanup trap.
: "${tmp:?}" "${name:?}"
host=dip-receiver.railway.internal
db=db.aaaaaaaaaaaaaaaaaaaa.supabase.co
docker network create --internal "$name-net" >/dev/null
docker network connect --alias "$db" "$name-net" "$name"
openssl req -new -x509 -nodes -days 1 -subj "/CN=$host" -addext "subjectAltName=DNS:$host" \
  -keyout "$tmp/ingress.key" -out "$tmp/ingress.crt" 2>/dev/null
DIP_RECEIVER_CERT_PEM=$(cat "$tmp/ingress.crt")
DIP_RECEIVER_KEY_PEM=$(cat "$tmp/ingress.key")
DIP_CA_PEM=$(cat "$tmp/server.crt")
RECEIVER_PASSWORD=$(cat "$tmp/receiver")
export DIP_RECEIVER_CERT_PEM DIP_RECEIVER_KEY_PEM DIP_CA_PEM RECEIVER_PASSWORD
docker run -d --name "$name-api" --network "$name-net" --network-alias "$host" \
  --read-only --tmpfs /tmp:mode=1777 --cap-drop ALL -e DIP_CLOUD=1 \
  -e PORT=9443 -e RAILWAY_ENVIRONMENT_NAME=staging -e RAILWAY_SERVICE_NAME=dip-receiver \
  -e RAILWAY_PRIVATE_DOMAIN="$host" -e DIP_RECEIVER_ORIGIN="https://$host:9443" \
  -e DIP_SUPABASE_REF=aaaaaaaaaaaaaaaaaaaa -e STORE_HOST="$db" -e DIP_STORE_PROFILE=supabase-direct \
  -e DIP_RECEIVER_KEY_PEM -e DIP_RECEIVER_CERT_PEM -e DIP_CA_PEM -e RECEIVER_PASSWORD dip-receiver:m23 >/dev/null
unset DIP_RECEIVER_KEY_PEM DIP_CA_PEM RECEIVER_PASSWORD
token=$(openssl rand -hex 32 | cut -c1-43)
digest=$(printf %s "$token" | sha256sum | cut -d' ' -f1)
admin -c "UPDATE tenancy.installation SET token_hash='$digest'"
probe() {
  TOKEN="$token" docker run -i --rm --network "$name-net" -e DIP_RECEIVER_CERT_PEM -e TOKEN \
    dip-receiver:m23 python - "$1" < lab/receiver_probe.py
}
probe 201 || { docker logs "$name-api"; exit 1; }
admin -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename='receiver'" >/dev/null
sleep 1
probe 201
if [[ ${DIP_GATEWAY_TEST:-0} == 1 ]]; then
  source lab/gateway.inc.sh
fi
if [[ ${DIP_INGRESS_TEST:-0} == 1 ]]; then
  source lab/ingress.inc.sh
fi
if [[ ${DIP_HOSTED_TEST:-0} == 1 ]]; then
  source lab/hosted.inc.sh
fi
admin -c "UPDATE tenancy.installation SET revoked_at=now()"
probe 401
if [[ ${DIP_HOSTED_TEST:-0} == 1 ]]; then
  # Revocation ends the hosted agent with a failure exit and no retry loop.
  [[ $(timeout 40 docker wait "$name-agent") == 1 ]]
  hosted_logs
  edge_down
  echo 'Verified that revocation stops the hosted agent'
fi
if [[ ${DIP_INGRESS_TEST:-0} == 1 ]]; then
  chain revoked
  ingress_logs
fi
echo 'Verified private HTTPS, heartbeat, pooled reconnect and revocation'
