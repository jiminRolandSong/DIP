# Telemetry from sample to finding

See the [system overview](../README.md#system-architecture) for the deployment boundary.
These paths describe separate operating modes. The public installation is a
synthetic PostgreSQL trial. MySQL is exercised in isolated labs. A production
ingress for customer installations remains a future deployment decision.

## Agent to cloud

```mermaid
sequenceDiagram
    participant P as Railway PostgreSQL
    participant A as DIP Agent
    participant W as Cloudflare Worker
    participant G as Railway Gateway
    participant R as Private Receiver
    participant S as Supabase PostgreSQL
    A->>P: Read permitted counters every 15 seconds
    P-->>A: Measurements and visibility
    A->>A: Allowlist fields and buffer sample
    A->>W: HTTPS installation request
    W->>G: Signed request via VPC and Tunnel
    G->>G: Verify signature and freshness
    G->>R: Forward via verified private TLS
    R->>S: Check scope and persist event
    S-->>R: Commit or known event
    R-->>G: Delivery status
    G-->>W: Filtered response
    W-->>A: Acknowledgement
```

[Ingress trust boundaries](adr/0021-cloudflare-ingress.md) ·
[Public projection](M29_6_MEASURED.md). The browser reads a bounded
projection. It never receives a store login. The separate scheduled probe
uses that same public surface for [Grafana](M29_8_CRON.md).

## Query analysis and incident detection

```mermaid
flowchart TD
    A["PostgreSQL or MySQL adapter in the lab"] --> B["Scoped counters and quality flags"]
    B --> C{"Comparable windows and sufficient visibility?"}
    C -->|No| D["Abstain and show missing evidence"]
    C -->|Yes| E["Compare last minute with five-minute baseline"]
    E --> F["Call rate and weighted mean time"]
    E --> G["Sampled waits when available"]
    F --> H{"Rule thresholds met?"}
    G --> H
    H -->|No| I["No matching finding"]
    H -->|Yes| J["Volume, slowdown or possible contention"]
    J --> K["Show evidence, alternative and next check"]
```

[Rule validation](M18_VALIDATION.md) is separate from [private notification
and replay logic](M28_REPLAY.md). A finding need not trigger an alert.
The optional evidence reviewer does not classify the event.

## Agent buffering and recovery

```mermaid
flowchart TD
    A["New sample"] --> B["Bounded SQLite queue"]
    B --> C["Select newest due packet"]
    C --> D{"Delivery result"}
    D -->|200 or 201| E["Remove acknowledged packet"]
    D -->|401 or 403| F["Retain and stop this drain"]
    D -->|Other permanent 4xx| G["Discard and count drop"]
    D -->|Transient including 408, 428 and 429| H["Persist jittered backoff up to 300 seconds"]
    H --> B
    E --> I["Continue within drain budget"]
    G --> I
    I --> C
    J["Restart with matching installation"] --> B
```

The [spool](../dip/spool.py) retains up to 240 packets and processes at most
eight per drain. Capacity limits can cause drops. An acknowledged duplicate
can be removed safely. The [two-site rehearsal](M22_NETWORK_KO.md) tests
queue survival, replay, deduplication and recovery after an isolated outage.
