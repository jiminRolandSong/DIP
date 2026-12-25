# 0018 · Private staging receiver on Railway

Accepted for local preparation only. The existing receiver requires direct
TLS and rejects forwarded headers. A Railway public HTTP edge terminates TLS
and cannot satisfy that contract directly. Preserve the ADR 0016 gateway
boundary. Use one private dual-stack listener and an independently issued
certificate for its internal name. An approved gateway must verify that
certificate and set the exact upstream authority. External ingress remains
a separate decision.

Use the managed receiver login only. Check effective privileges before
listening and use transaction-local settings to avoid pooler startup
options. Bound unauthenticated work per process and retain the shared
organization limits in PostgreSQL. A global limit can penalize unrelated
agents during a flood. Maintain source limits at a future trusted gateway.

A failed startup blocks this listener. Without an HTTP health endpoint,
deployment status alone cannot demonstrate readiness. Require a verified
private TLS probe and authenticated synthetic delivery before acceptance.
