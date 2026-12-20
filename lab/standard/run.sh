#!/usr/bin/env bash
# Entry point accepts no database destinations. All targets belong to check-resume.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
export DIP_STANDARD_DIR
DIP_STANDARD_DIR=$(mktemp -d)
trap 'rm -rf "$DIP_STANDARD_DIR"' EXIT
curl -fsS --max-time 30 https://raw.githubusercontent.com/scikit-learn/scikit-learn/1.6.1/sklearn/datasets/data/iris.csv -o "$DIP_STANDARD_DIR/iris.csv"
echo "f13ffa8fdd56fd8e6c8d16d4081a3fbd3114bcd0aae4256c43205169cd9d1449  $DIP_STANDARD_DIR/iris.csv" | sha256sum -c -
build=()
if [[ ${DIP_BUILD_CA:-0} == 1 ]]; then build+=(--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt); fi
docker build "${build[@]}" -t dip-sysbench:m21 lab/standard
docker build "${build[@]}" -t dip-agent:m19 -f Dockerfile.agent .
export DIP_REMOTE_IMAGE=dip-agent:m19 DIP_TENANT_TEST=1 DIP_REMOTE_TEST=1 PG_MAJOR=18
bash lab/check-resume.sh
