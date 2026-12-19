#!/bin/bash
# Fetch the pinned SmolLM2 135M Q4_K_M GGUF only on operator request.
set -euo pipefail
umask 077
mkdir -p measurements
digest=ed5fa30c487b282ec156c29062f1222e5c20875a944ac98289dbd242e947f747
file=measurements/smollm.gguf
check() { echo "$digest  $1" | sha256sum --check --status; }
if [ -f "$file" ] && check "$file"; then chmod 644 "$file"; exit 0; fi
temp=$(mktemp measurements/model.XXXXXX)
trap 'rm -f "$temp"' EXIT
token=$(curl -fsS 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:ai/smollm2:pull' |
    python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
printf 'Authorization: Bearer %s\n' "$token" | curl -fsSL --proto '=https' --max-time 180 -H @- \
    "https://registry-1.docker.io/v2/ai/smollm2/blobs/sha256:$digest" -o "$temp"
check "$temp"
chmod 644 "$temp"
mv "$temp" "$file"
