# Worker in workerd, tunnel stand-in, loopback gateway, private receiver, store.
# Needs "npm ci" in web/ and worker/, then "npm run build" in worker/. Sourced by receiver.inc.sh.
: "${tmp:?}" "${name:?}" "${host:?}" "${digest:?}" "${token:?}"
docker network create --internal "$name-in" >/dev/null
docker network connect --alias "$host" "$name-in" "$name-api"
ingress_key="lab-1.$(openssl rand 32 | base64 -w0 | tr '+/' '-_' | tr -d '=')"
# Correct shape, random content. No such tunnel exists.
tunnel_token=$(printf '{"a":"%s","t":"00000000-0000-4000-8000-000000000000","s":"%s"}' \
  "$(openssl rand -hex 16)" "$(openssl rand -base64 32)" | base64 -w0)
install -m 0555 lab/tunnel_stub.py "$tmp/cloudflared"
ingress() {
  local ca=$1
  shift
  DIP_RECEIVER_CA_PEM="$ca" DIP_INGRESS_KEY="$ingress_key" TUNNEL_TOKEN="$tunnel_token" \
    docker run -d --name "$name-ingress" --network "$name-in" --network-alias ingress \
    --read-only --cap-drop ALL --security-opt no-new-privileges \
    -e RAILWAY_ENVIRONMENT_NAME=staging -e RAILWAY_SERVICE_NAME=dip-ingress \
    -e DIP_PUBLIC_HOST=dip-ingress.example.workers.dev -e DIP_DEMO_SHA256="$digest" \
    -e DIP_RECEIVER_CA_PEM -e DIP_INGRESS_KEY -e TUNNEL_TOKEN "$@" >/dev/null
}
stub=(-v "$tmp/cloudflared:/usr/local/bin/cloudflared:ro" dip-ingress:m23)
chain() {
  local ip
  ip=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$name-in\").IPAddress}}" "$name-ingress")
  TARGET="$ip" TOKEN="$token" INGRESS_KEY="$ingress_key" node worker/test/chain.mjs "$1"
}
ingress_logs() {
  local logs value
  logs=$(docker logs "$name-ingress" 2>&1; docker logs "$name-api" 2>&1)
  for value in "$token" "$digest" "$ingress_key" "${ingress_key#*.}" "$tunnel_token" DIP_LOG_CANARY 192.0.2.10; do
    if [[ $logs == *"$value"* ]]; then
      echo "Unexpected sensitive log output" >&2
      exit 1
    fi
  done
}

# An untrusted receiver certificate stops delivery before the token is sent.
ingress "$(cat "$tmp/server.crt")" "${stub[@]}"
chain untrusted
docker rm -f "$name-ingress" >/dev/null

ingress "$DIP_RECEIVER_CERT_PEM" "${stub[@]}"
chain deliver
# Peers on the private network reach neither the gateway nor the tunnel metrics.
docker run --rm -i --network "$name-in" dip-ingress:m23 python - <<'PY'
import socket
for port in (8080, 20241):
    try:
        socket.create_connection(("ingress", port), 2)
    except ConnectionRefusedError:
        continue
    raise SystemExit(f"Port {port} is reachable")
PY
[[ $(docker exec "$name-ingress" id -u) == 10001 ]]
docker stop -t 20 "$name-ingress" >/dev/null
[[ $(docker inspect -f '{{.State.ExitCode}}' "$name-ingress") == 0 ]]
docker start "$name-ingress" >/dev/null
chain recover
ingress_logs
echo 'Verified Worker signature, loopback isolation, stored sample, clean stop and recovery'

# The real connector accepts the flags, cannot connect, and takes the service down.
docker rename "$name-ingress" "$name-stubbed"
ingress "$DIP_RECEIVER_CERT_PEM" dip-ingress:m23 \
  python -c 'import dip.ingress as i; i.STARTUP = 5; i.main()'
code=$(timeout 40 docker wait "$name-ingress")
[[ $code == 1 ]]
ingress_logs
docker rm "$name-ingress" >/dev/null
docker rename "$name-stubbed" "$name-ingress"
echo 'Verified visible failure of an unconnected tunnel without secret output'
