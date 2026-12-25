#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
target=${1:-receiver}
[[ "$target" == receiver || "$target" == gateway ]] || exit 2
if [[ ${DIP_BUILD_CA:-0} == 1 ]]; then
  # BuildKit-only trust mount. Never include the local CA in a Railway upload.
  sed 's|^RUN |RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true |' Dockerfile."$target" |
    docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -f - -t dip-"$target":m23 .
else
  docker build -f Dockerfile."$target" -t dip-"$target":m23 .
fi
