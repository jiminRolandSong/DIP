# Telemetry from sample to finding

See the [system overview](../README.md#system-architecture) for the deployment boundary.
These paths describe separate operating modes. The public installation is a
synthetic PostgreSQL trial. MySQL is exercised in isolated labs. A production
ingress for customer installations remains a future deployment decision.

## Agent to cloud

![From read-only counters through the signed ingress to a storage acknowledgement](diagrams/ingestion.png)

[Full size](diagrams/ingestion.png) · [Mermaid source](diagrams/ingestion.mmd)

[Ingress trust boundaries](adr/0021-cloudflare-ingress.md) ·
[Public projection](M29_6_MEASURED.md). The browser reads a bounded
projection. It never receives a store login. The separate scheduled probe
uses that same public surface for [Grafana](M29_8_CRON.md).

## Query analysis and incident detection

![Query window validation, abstention and evidence-based findings](diagrams/analysis.png)

[Full size](diagrams/analysis.png) · [Mermaid source](diagrams/analysis.mmd)

[Rule validation](M18_VALIDATION.md) is separate from [private notification
and replay logic](M28_REPLAY.md). A finding need not trigger an alert.
The optional evidence reviewer does not classify the event.

## Agent buffering and recovery

![Agent queue, delivery responses and retry decisions](diagrams/recovery.png)

[Full size](diagrams/recovery.png) · [Mermaid source](diagrams/recovery.mmd)

Transient failures include HTTP 408, 428 and 429. The Agent schedules a retry with jittered backoff capped at 300 seconds. Other permanent 4xx responses count as drops except for 401 and 403, which stop the drain.
The [spool](../dip/spool.py) retains up to 240 packets and processes at most
eight per drain. Capacity limits can cause drops. An acknowledged duplicate
can be removed safely. The [two-site rehearsal](M22_NETWORK_KO.md) tests
queue survival, replay, deduplication and recovery after an isolated outage.
