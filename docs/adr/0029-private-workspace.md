# 0029 · Separate personal traffic from the public demonstration

Accepted for isolated rehearsal. Hosted rollout needs separate approval.

The public gateway builds a live public view for one synthetic installation.
Routing personal samples through that view could expose them. A dedicated
private workspace listener serves M25 sessions and aliases on a distinct
HTTPS origin. The PC runs the synthetic shop and outbound M24 agent.
The database password stays on that PC.

The listener checks TLS, Host, edge protocol and browser POST Origin.
Browser sessions cannot submit telemetry. Agent requests use only the
two validated v2 routes and a bearer token. Reuse the gateway's fixed TLS
forwarding function without its live dashboard or cache. The private
receiver enforces t006 quotas. The managed invitation overlay revokes
direct ingestion from the web login. The service refuses unexpected grants.
The tunnel and the private network are trusted boundaries. The protocol
header alone cannot authenticate a tunnel.

Require a fresh t007 store. Public demo data, managed migration history
and the original local workflow remain independent. This trades in-place
reuse for a smaller migration risk. Additional capacity and cost remain
unverified. See the [operator gates](../M25_5_CLOUD.md).
