# ADR 0006 · Private collector monitoring

Accepted for M7. The M4 lab met collection budgets but short waits escaped
sampling. Keep the 15-second cadence. Monitor whether the single local
collector is committing usable transactions independently of query visibility.
Existing outage checks show a live process can have an unavailable source
or store. A liveness check alone cannot identify that condition.

The opt-in Compose overlay connects Prometheus to the API on a private
scrape network and Grafana to Prometheus on a separate network. Neither
monitor receives database credentials. Grafana exposes a loopback viewer.
Use one static target. Multiple processes, external notifications, hosted
monitoring and monitoring Prometheus itself are outside this decision.

GET /metrics returns Prometheus text format 0.0.4 only with DIP_MONITORING=1
outside cloud mode. The JSON history API remains at /api/v1/metrics.
The exporter reads worker memory without a probe, database access or writes.
One writer publishes an immutable pair of monotonic commit time and duration
only after the transaction succeeds. Sampling timeouts, backoff, duplicate
slots and failed writes do not refresh it. A subsequent analysis or cleanup
failure can increment the failure counter without invalidating that commit.

| Series | Meaning |
|---|---|
| dip_collector_fresh | 1 through age 30 seconds, 0 before first success or after expiry |
| dip_collector_failures_total | Cumulative process failures including maintenance |
| dip_collector_last_success_age_seconds | Seconds since the last usable commit |
| dip_collector_last_success_duration_seconds | Poll start through commit, excluding downstream analysis |

Age and duration are absent until the first success. Restart clears process
state. No application labels are emitted. The scrape limits output to four
samples and 4 KB. Prometheus adds job and instance and its own diagnostics.
The single alert aggregates away target labels and treats missing series as
unhealthy. A 30-second hold avoids transient restarts. Grafana shows alert
state and recovery without delivering messages externally. Local retention
targets 24 hours or 100 MB of blocks. WAL and active head need extra space.
