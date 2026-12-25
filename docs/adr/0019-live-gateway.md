# 0019 · One synthetic installation at the staging gateway

Accepted for isolated rehearsal only. [ADR 0022](0022-hosted-agent-workload.md) extends the
view with derived rates and rule signals. [ADR 0024](0024-one-public-site.md)
places the walkthrough beside it on the Worker. Keep the hosted operator API, Workspace,
receiver and static walkthrough off the public route. A prospective Railway
edge terminates HTTPS. Its HTTP hop to the gateway is a new trust boundary.
Before release verify HTTP handling, private network isolation, exact Host,
scheme overwrite, source limits and log redaction. Forwarded headers alone
cannot authenticate the proxy. Block launch if these guarantees are unavailable.

The gateway accepts one dedicated, high-entropy synthetic token by fingerprint.
Only the receiver can authorize the token against PostgreSQL. A short-lived
in-memory view retains heartbeat time and up to 40 tuples of observation
time, active sessions and waiting sessions after a 201. Return ages and counts
only. Discard other fields. Restricted or stale samples must never imply zero
activity. Previously accepted history can remain visible for up to ten minutes
after revocation. Stop the gateway immediately for emergency withdrawal.

Use a single replica. Reads cost no database connections. A process restart
clears history. Global request budgets protect the upstream but allow denial
of service across sources. Do not extend this design to tenant dashboards.
