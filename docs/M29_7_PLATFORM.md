# M29.7 · DIP Platform Health

The [scheduled public subset](M29_8_CRON.md) has a separate deployment boundary.

The operator dashboard has UID `avv9lz`. Select **staging**. Its six
instant cards need recent samples. A blank panel can indicate an absent
input, insufficient permission or a stopped sender. The dashboard cannot
collect data by itself. Refresh it after a test. No local or customer
database is involved. See [ADR 0035](adr/0035-platform-export.md).

## Isolated checks

Use Python 3.12, uv and a clean environment. The Docker check creates a
disposable PostgreSQL cluster and tests a dedicated login with verified TLS.

```sh
uv sync --locked
uv run pytest -q tests/test_platform_metrics.py tests/test_monitoring.py
bash lab/check-managed.sh metrics
```

## Operator inputs

Keep this process off customer machines and separate from DIP services.
Use an isolated Linux account and secret manager. Do not paste credentials
into commands, chat or repository files. Start with only the public probe.

```sh
uv run --locked --no-dev --group observability python -m dip.platform_metrics
```

This reads the public staging feed once, reports counts and missing
families, and sends nothing to Grafana. Additional inputs are opt-in.
All names below have the `dip_` prefix in Prometheus.

| Input | Families | Required configuration |
|---|---|---|
| Staging Worker | agent_heartbeat_age_seconds, agent_queued_samples, agent_dropped_samples, agent_storage_error, sample_age_seconds, feed_duration_seconds, feed_success | Fixed HTTPS /live.json, 8192 bytes maximum. Duration includes the network round trip. |
| Railway | service_cpu_cores, service_memory_bytes, agent_volume_used_bytes | Set DIP_METRICS_ENVIRONMENT_ID to the verified staging UUID. Install a reviewed Railway CLI supporting o11y query and usage JSON. Use a dedicated restricted CLI profile or scoped RAILWAY_API_TOKEN. Never use a personal admin token. |
| Agent file accounting | agent_files_allocated_bytes | Also set DIP_METRICS_DISK_LOG=1 only if the Agent already emits the optional --disk-log diagnostic and log access is approved. Reads at most one matching message from the last 20 minutes. Missing or differently structured logs yield a gap. This covers regular files at the top level only. |
| Store | store_size_bytes | Set DIP_METRICS_STORE_REF, DIP_METRICS_STORE_PASSWORD and DIP_CA_FILE or DIP_CA_PEM for the DIP staging store. Direct TLS by default. Optional DIP_METRICS_STORE_HOST selects the Supabase session pooler on 5432. |
| Railway forecast | railway_projected_usd | Optional DIP_METRICS_WORKSPACE_ID. Requires authorized CLI usage access. The estimate covers the current Railway billing period. |
| All providers | total_projected_usd | Also supply DIP_OTHER_PROVIDERS_USD and DIP_OTHER_PROVIDERS_AS_OF (UTC epoch seconds). Confirm the complete remaining provider forecast for the same period, including Grafana, before setting it. Expires after 24 hours. |

The store requires a separately approved login named `dip_metrics` with
CONNECT to postgres, no role memberships or elevated flags, no tenancy
USAGE or table access. Review inherited PUBLIC privileges and use a
read-only default. Never change shared grants as part of this procedure.
The query uses pg_database_size in a read-only transaction. Do not substitute
a service key or privileged account. Verify the project and CA out of band.

RailQL uses five-minute windows with 60-second buckets. CPU time rates
give cores. Memory and volume values use bytes. Omit buckets older than
180 seconds. Only the five DIP staging service names may be exported.
The [CLI contract](https://docs.railway.com/cli/observability) requires
user or workspace authorization. Project tokens cannot run these queries.

## Approval-gated first delivery

1. Confirm input permissions, a private dashboard, current quotas and a
   total forecast below USD 13. Review stopping at USD 15. Do not change
   the bounded trial or add a scheduler. Verify service and workspace IDs.
2. Obtain the stack's OpenTelemetry host and numeric instance ID in Grafana
   Cloud. Supply DIP_OTLP_HOST (hostname only, remove https:// and /otlp),
   DIP_OTLP_INSTANCE and a short-lived DIP_OTLP_TOKEN with only metrics:write
   for this stack. The exporter accepts single-label production gateways and
   the pinned regional AWS hostname in REGIONAL_GATEWAY. Supply the raw token
   through a secret manager. DIP builds the Basic header and appends the
   metrics path automatically. The Grafana dashboard connector cannot authorize ingestion.
3. Review a dry run. With explicit approval, append `--send` to the dry-run
   command for one POST to /otlp/v1/metrics. Optionally append `--cycles 5`
   for five foreground probes with a minute between them. An export failure
   stops the run. Exit 1 means at least one requested source was unavailable,
   2 indicates export or argument failure. Check the missing families too.
4. Confirm recent samples using the following PromQL and refresh the
   dashboard. Check provider units, labels and source timestamps. Acceptance
   alone cannot verify storage. Keep live rollout on hold if fields differ.

```promql
count by (__name__) ({__name__=~"dip_.*",environment="staging"})
```

The maximum is 22 application series across 14 families. One cycle reads
the feed once, runs up to three metric queries, one log query, one billing
command and one store probe, then sends at most 16 KiB when approved.
CLI commands may perform multiple API calls. No plan or rate allowance
is assumed. For sustained operation review a separate runner, lower
frequency for billing and disk, provider usage and absence alerts first.
Stop the process and revoke the dedicated credentials to withdraw access.
No existing observations or dashboards need removal.
