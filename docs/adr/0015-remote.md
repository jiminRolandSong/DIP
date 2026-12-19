# 0015 · Isolate outbound agents and HTTPS ingestion

Use a separate executable and private, file-based settings. Keep the
loopback lab unchanged. Reuse both adapters, the strict v2 event contract,
the bounded SQLite queue and the existing token revision checks. A file
lock prevents concurrent remote writers and a configuration fingerprint
prevents replay to a changed destination. Protect the volume at rest.

The machine-only TLS service has no browser routes. Its login can call
one quota wrapper that locks the active installation before charging an
organization budget and invoking the existing push function. Separate
fixed UTC-minute budgets reserve heartbeat capacity during replay.
Minute boundaries allow bursts. The ingress concurrency cap is local
to each process. External traffic still needs edge limits and a separate
release review. A valid installation token cannot establish data truth.
