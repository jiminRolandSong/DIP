#!/usr/bin/env bash
# One local rehearsal, with no destination or production credentials as inputs.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# )) || [[ $(id -u) == 0 ]]; then
  echo 'Run without arguments as a non-root Docker user.' >&2
  exit 2
fi
build=()
if [[ ${DIP_BUILD_CA:-0} == 1 ]]; then
  build+=(--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt)
fi
docker build "${build[@]}" -t dip-agent:m23 -f Dockerfile.agent .
unset DIP_STANDARD_DIR DIP_TRIAL DIP_PREVIOUS_IMAGE DIP_ENROLL_DEMO DIP_PORTAL_TEST
export PG_MAJOR=18 DIP_REMOTE_IMAGE=dip-agent:m23
export DIP_STAGE_TEST=1 DIP_REMOTE_TEST=1 DIP_TENANT_TEST=1
bash lab/check-resume.sh
