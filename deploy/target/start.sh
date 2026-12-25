#!/bin/bash
# Synthetic target for the hosted demo. Runs as postgres. Holds verifiers, not passwords.
set -euo pipefail
umask 077
verifier='^SCRAM-SHA-256\$[0-9]{4,6}:[A-Za-z0-9+/=]{16,64}\$[A-Za-z0-9+/=]{44}:[A-Za-z0-9+/=]{44}$'
if [[ $(id -u) == 0 || ${RAILWAY_ENVIRONMENT_NAME:-} != staging || ${RAILWAY_SERVICE_NAME:-} != dip-demo-target ||
  ! ${DIP_DEMO_ID:-} =~ ^dipdemo-[a-f0-9]{16}$ ||
  ! ${DIP_OBSERVER_VERIFIER:-} =~ $verifier || ! ${DIP_WORKLOAD_VERIFIER:-} =~ $verifier ||
  ! ${DIP_OBSERVER_STATS:-0} =~ ^[01]$ || -z ${DIP_TARGET_CERT_PEM:-} || -z ${DIP_TARGET_KEY_PEM:-} ||
  -n ${DATABASE_URL:-}${RAILWAY_PUBLIC_DOMAIN:-}${RAILWAY_TCP_PROXY_DOMAIN:-}${RAILWAY_TOKEN:-}${RAILWAY_API_TOKEN:-} ||
  -n ${OBSERVER_PASSWORD:-}${WORKLOAD_PASSWORD:-}${DIP_AGENT_TOKEN:-}${STORE_HOST:-} ]]; then
  echo 'Expected an isolated staging demo target' >&2
  exit 2
fi
printf '%s\n' "$DIP_TARGET_CERT_PEM" >/dev/shm/server.crt
printf '%s\n' "$DIP_TARGET_KEY_PEM" >/dev/shm/server.key
unset DIP_TARGET_CERT_PEM DIP_TARGET_KEY_PEM
# Only peer authentication can reach this login. Nobody needs the password.
POSTGRES_PASSWORD=$(head -c 32 /dev/urandom | base64)
export POSTGRES_PASSWORD
exec docker-entrypoint.sh postgres \
  -c cluster_name="$DIP_DEMO_ID" -c hba_file=/etc/dip/pg_hba.conf \
  -c ssl=on -c ssl_cert_file=/dev/shm/server.crt -c ssl_key_file=/dev/shm/server.key \
  -c shared_preload_libraries=pg_stat_statements -c pg_stat_statements.max=100 -c pg_stat_statements.track=top \
  -c max_connections=20 -c shared_buffers=32MB -c work_mem=2MB -c maintenance_work_mem=32MB \
  -c temp_file_limit=64MB -c max_parallel_workers_per_gather=0 -c jit=off \
  -c wal_level=minimal -c max_wal_senders=0 -c min_wal_size=32MB -c max_wal_size=128MB \
  -c autovacuum_naptime=60s -c log_statement=none -c log_min_error_statement=panic \
  -c log_error_verbosity=terse \
  -c log_min_messages=fatal -c log_connections=off -c log_checkpoints=off
