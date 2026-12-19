#!/usr/bin/env bash
# Optional, synthetic-only model evaluation. No downloads or shared endpoints.
set -euo pipefail
cd "$(dirname "$0")/.."
digest=$(sed -n 's/^digest=//p' lab/model.sh)
echo "$digest  measurements/smollm.gguf" | sha256sum --check
image=$(awk '/image:/ {print $2}' compose.model.yaml)
id=$(docker run -d --pull never --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  --memory 1g --cpus 2 -v "$PWD/measurements/smollm.gguf:/model.gguf:ro" \
  -p 127.0.0.1:18080:8080 "$image" -m /model.gguf --host 0.0.0.0 --port 8080 \
  -c 1024 -t 2 -np 1 --no-webui --log-disable)
trap 'docker stop "$id" >/dev/null 2>&1 || true' EXIT
curl --noproxy '*' -fsS --retry 20 --retry-all-errors --retry-delay 1 http://127.0.0.1:18080/health >/dev/null
DIP_COPILOT=1 DIP_MODEL_TEST=1 uv run pytest -q -s tests/test_performance.py -k live_model
