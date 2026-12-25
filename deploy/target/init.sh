#!/bin/bash
# Runs once from the official entrypoint, over the local socket only.
set -euo pipefail
psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -f /etc/dip/preflight.sql
psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -v id="$DIP_DEMO_ID" \
  -v observer="$DIP_OBSERVER_VERIFIER" -v workload="$DIP_WORKLOAD_VERIFIER" \
  -v stats="${DIP_OBSERVER_STATS:-0}" -f /etc/dip/target.sql
psql -X -v ON_ERROR_STOP=1 -U postgres -d lab -f /etc/dip/statements.sql
