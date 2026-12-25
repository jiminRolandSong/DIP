#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${DIP_BUILD_CA:-0} == 1 ]]; then
  # BuildKit-only trust mount. Never include the local CA in a Railway upload.
  sed 's|^RUN |RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true |' Dockerfile.receiver |
    docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -f - -t dip-receiver:m23 .
else
  docker build -f Dockerfile.receiver -t dip-receiver:m23 .
fi
