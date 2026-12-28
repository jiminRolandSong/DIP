# 0035 · Isolate platform metrics from public and tenant processes

Accepted for implementation and isolated checks. Live export and scheduling
require separate approval. [Operator guide](../M29_7_PLATFORM.md).

ADR 0006 protects the local scrape endpoint. Keep that boundary intact.
Use an independent, outbound-only process for the one staging stack.
Take only public feed counters, selected service measurements, an optional
allocated byte count from the existing disk diagnostic, and the size of
the DIP store. Never request target access. An optional forecast distinguishes
Railway workspace charges from confirmed provider totals.

Use the official Railway CLI for RailQL. Its credentials may be broader
than metrics access. Use a dedicated identity and isolated home and omit
this input if scope cannot be constrained. A dedicated TLS store login
can read its own database size without access to tenant tables. Do not
reuse application credentials. Send only fixed gauge names, numbers and
bounded environment and service labels. Raw provider responses, diagnostic
log lines, identifiers and exceptions stay out of the batch and console.

Use OTLP/HTTP Protobuf with a metrics-only Grafana Cloud policy. Fail on
redirects, malformed success or rejected points. Report input failures
independently. Emit a failed availability probe when the feed fails and
leave missing measurements absent. No listener, remote commands, queue,
schema migration, provider writes outside explicit export or automatic retries.
