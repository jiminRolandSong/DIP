#!/bin/sh
set -eu
RECEIVER_PASSWORD=$(cat /tls/password)
export RECEIVER_PASSWORD
exec uvicorn dip.receiver:create_app --factory --host 0.0.0.0 --port 9443 \
  --ssl-certfile /tls/server.crt --ssl-keyfile /tls/server.key \
  --no-access-log --no-proxy-headers
