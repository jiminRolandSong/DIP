# Simulate the Railway HTTPS edge. Only the receiver is attached to the store.
: "${tmp:?}" "${name:?}" "${host:?}" "${digest:?}"
docker network create --internal "$name-back" >/dev/null
docker network create --internal "$name-front" >/dev/null
docker network connect --alias "$host" "$name-back" "$name-api"
docker run --rm --network "$name-back" dip-gateway:m23 python -c 'import ssl; from dip.gateway import forward, HEARTBEAT; assert forward(HEARTBEAT, b"", "", ssl.create_default_context()) == 502'
public=lab.up.railway.app
openssl req -new -x509 -nodes -days 1 -subj "/CN=$public" -addext "subjectAltName=DNS:$public" \
  -keyout "$tmp/edge.key" -out "$tmp/edge.crt" 2>/dev/null
cat > "$tmp/edge.conf" <<'CONF'
events {}
http {
  access_log off;
  server {
    listen 443 ssl;
    ssl_certificate /edge.crt;
    ssl_certificate_key /edge.key;
    location / {
      proxy_set_header Host $host;
      proxy_set_header X-Forwarded-Proto $scheme;
      proxy_set_header X-Forwarded-For $remote_addr;
      resolver 127.0.0.11 valid=1s ipv6=off;
      set $upstream gateway:8080;
      proxy_pass http://$upstream;
    }
  }
}
CONF
docker create --name "$name-edge" --network "$name-back" --entrypoint nginx \
  nginx:stable-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce \
  -g 'daemon off;' -c /edge.conf >/dev/null
tar -C "$tmp" -cf - edge.crt edge.key edge.conf | docker cp - "$name-edge:/"
docker network connect --alias "$public" "$name-front" "$name-edge"
docker start "$name-edge" >/dev/null
peer=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$name-back\").IPAddress}}" "$name-edge")
DIP_RECEIVER_CA_PEM="$DIP_RECEIVER_CERT_PEM" docker run -d --name "$name-gateway" \
  --network "$name-back" --network-alias gateway --read-only --cap-drop ALL \
  -e DIP_EDGE_PEERS="$peer" -e PORT=8080 -e RAILWAY_ENVIRONMENT_NAME=staging -e RAILWAY_SERVICE_NAME=dip-gateway \
  -e RAILWAY_PUBLIC_DOMAIN="$public" -e DIP_RECEIVER_CA_PEM -e DIP_DEMO_SHA256="$digest" dip-gateway:m23 >/dev/null
EDGE_CA=$(cat "$tmp/edge.crt") TOKEN="$token" docker run -i --rm --network "$name-front" \
  -e TOKEN -e EDGE_CA dip-gateway:m23 python - < lab/gateway_probe.py
echo 'Verified edge TLS, private receiver TLS, stored sample and public projection'
# A second internal peer cannot claim the edge identity with HTTP headers.
docker run --rm -i --network "$name-back" dip-gateway:m23 python - <<'PY'
from http.client import HTTPConnection
for method,path in [("GET","/live.json"),("POST","/api/v2/agent/heartbeat")]:
    conn=HTTPConnection("gateway",8080,timeout=3)
    conn.request(method,path,headers={"Host":"lab.up.railway.app",
        "X-Forwarded-Proto":"https","X-Forwarded-For":"192.0.2.2"})
    assert conn.getresponse().status==403
    conn.close()
PY
for service in edge gateway api; do
  logs=$(docker logs "$name-$service" 2>&1)
  if [[ $logs == *"$token"* || $logs == *"$digest"* || $logs == *DIP_LOG_CANARY* ]]; then
    echo "Unexpected sensitive log output" >&2
    exit 1
  fi
done
unset logs
echo 'Verified internal peer rejection and local log redaction'
