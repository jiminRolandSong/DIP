#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
target=${1:-receiver}
[[ "$target" =~ ^(receiver|gateway|ingress|hosted|workload|target)$ ]] || exit 2
if [[ $target == target && ${PG_MAJOR:-18} == 16 ]]; then
  # Lab only. The hosted target is PostgreSQL 18.
  image=$(grep -m1 -o 'postgres:16-bookworm@sha256:[a-f0-9]*' compose.yaml)
  sed "s|^FROM postgres:.*|FROM $image|" Dockerfile.target | docker build -f - -t dip-target:pg16 .
elif [[ ${DIP_BUILD_CA:-0} == 1 ]]; then
  # BuildKit-only trust mount. Never include the local CA in a Railway upload.
  sed 's|^RUN |RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true |' Dockerfile."$target" |
    docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -f - -t dip-"$target":m23 .
else
  docker build -f Dockerfile."$target" -t dip-"$target":m23 .
fi
