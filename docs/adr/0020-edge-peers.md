# 0020 · Restrict the synthetic gateway to verified edge peers

Local rehearsal only. Supersedes the header-only assumption in ADR 0019.
Keep Uvicorn proxy handling disabled. Require the actual socket peer to match
one of the independently verified, exclusive unicast IPs in DIP_EDGE_PEERS.
Require a single overwritten client IP and HTTPS scheme. Reject chains and
ambiguous sources. Canonicalize mapped IPv4. Never trust all private addresses.

The one-second read and write windows store at most 40 and 12 entries.
Limit a single source to 16 reads and 8 writes within those same windows.
Shared NAT can throttle legitimate viewers. IP rotation can exhaust global
capacity. Retain provider-level protection and tenant quotas.

An IP allowlist depends on exclusive routing and stable ownership. Observing
an address in logs cannot establish that guarantee. If the platform cannot
prove this, block public launch pending an authenticated ingress design.
Local container logs cannot attest to provider request logs.
