# 0021 · Authenticate Cloudflare ingress with signed requests

Implemented for local rehearsal only. No Cloudflare or Railway resource exists
for this profile. Platform facts were read from vendor documentation on
2026-12-25 and must be checked again before a deployment.

## Context

ADR 0020 accepts traffic only from exclusive edge addresses and blocks launch
when the provider cannot guarantee them. Railway gives no such guarantee today.
Its fallback is an authenticated ingress design, which this record defines.

## Decision

Add an independent profile. Keep the ADR 0020 profile and its checks unchanged.

```
Agent or browser → HTTPS → Worker → VPC Service → tunnel (QUIC)
  → cloudflared → 127.0.0.1:8080 gateway → HTTPS → receiver → TLS → PostgreSQL
```

- **Identity is a signature, not a network position.** The gateway reads only
  six X-DIP headers. It ignores forwarded headers, including CF-Connecting-IP.
- **Signed text.** Version, key name, timestamp, nonce, public host, method,
  path, client address, body SHA-256 and Authorization SHA-256, one per line.
  HMAC-SHA256 comes from Python hmac and WebCrypto. Comparison is constant time.
- **Freshness.** 30 seconds of age and 5 seconds of clock lead.
- **Replay.** One process remembers up to 4096 nonces. Quotas admit at most
  52 requests a second, so the set cannot fill under load. If it fills anyway,
  requests fail with 503 and no live nonce is evicted. After a start, the
  gateway answers 503 to any signature the previous process could have accepted.
- **Rotation.** The gateway accepts one or two named keys. Add the next key,
  switch the Worker, then remove the old key.
- **Loopback only.** The gateway and tunnel metrics listen on 127.0.0.1. The
  service has no Railway domain, TCP proxy or private listener.
- **One container, two processes.** The gateway supervises cloudflared because
  a tunnel on another host would need a private listener. Either process ending
  stops both with exit code 1. A tunnel that does not connect in 60 seconds
  does the same. SIGTERM stops the tunnel first, then the gateway.
- **Fixed destination.** The Worker has one VPC Service binding. The service
  configuration sets host and port. Client input cannot change them.
- **403 never reaches an agent.** An agent drops its credential on 401 or 403.
  The Worker maps ingress faults to 502, which the agent retries. Responses that
  Cloudflare makes without running the Worker are outside this rule. The hosted
  agent from [ADR 0022](0022-hosted-agent-workload.md) detects and retries them.

## Trust boundaries

| Boundary | Authentication | What crosses it |
|---|---|---|
| Client → Worker | Public TLS, installation token on writes | Allowlisted routes only |
| Worker → cloudflared | Cloudflare account and tunnel token | Signed request, token |
| cloudflared → gateway | HMAC signature | Same, plain HTTP on loopback |
| Gateway → receiver | Pinned private CA and exact name | Token and body |
| Receiver → PostgreSQL | TLS verify-full, receiver role | ADR 0017 and 0018 |

## Threat model

| Threat | Control | Residual risk |
|---|---|---|
| Direct call from the Railway network | Loopback listener, signature | None known |
| Another Worker or tunnel route in the account | Signature | Holder of the Worker key |
| Spoofed client address | Worker overwrites it, signature covers it | Trust in CF-Connecting-IP |
| Edited or replayed request | Body digest, nonce, 30-second window | A replay to a second replica. Event IDs still stop duplicates |
| Stolen ingress key | Rotation, token still required for writes | Forged reads and quota identity until rotation |
| Stolen installation token | Revocation at the receiver | Synthetic writes until revoked |
| Flooding | Worker limits, then strict gateway quotas | Free daily quota can be exhausted |
| Oversized or slow body | Streamed limits, timeouts | Open Worker requests at Cloudflare |
| Compromised cloudflared | Separate environment, unreadable parent process | Sees tokens in transit. Can call the receiver address, not authenticate |
| Compromised Cloudflare account | Outside this design | Can read tokens, reroute the tunnel and tail its logs |
| Secrets in logs | No application logs, Workers Logs off, tunnel level warn | Provider logs unverified |

## Limitations

- Workers VPC is beta. It is free during the beta, and its API and price may
  change.
- Workers VPC needs QUIC on outbound UDP 7844. Railway documentation does not
  say whether that is allowed. If not, the container exits after 60 seconds.
- A VPC Service that targets 127.0.0.1 follows from the documentation but has
  not been created. The headers that path adds have not been observed either.
- Worker rate limits are approximate and apply per Cloudflare location. The
  gateway quotas are exact because there is one process.
- The Free plan allows 100,000 Worker requests a day. One agent uses about
  11,520 and one visible page 5,760 since M23.4. The page itself is free static content.
- Keep one replica and zero deployment overlap. Nonces and the live view are in
  memory. A restart clears both.
- A loopback listener rules out a Railway health check. Process exit is the
  failure signal.

## Fallback

1. Workers VPC fails or changes: leave the Worker in place. It answers 502 and
   agents queue events on disk. The receiver and stored data are unaffected.
   Stop the agent before removing the workers.dev route, because Cloudflare
   then answers 404 and an agent discards events on 404.
2. A longer outage: publish the tunnel under a custom hostname protected by a
   Cloudflare Access service token. The signature and gateway stay the same.
   This needs a domain and separate approval.
3. Leave Cloudflare: use the ADR 0020 profile, only after its provider evidence
   exists. It remains blocked until then.

## Alternatives

- **Access service token alone.** It authenticates the caller but does not bind
  the body, path or client address.
- **Workers VPC OIDC tokens.** They identify the Worker without a shared key but
  do not cover the body. Reconsider them after the beta.
- **mTLS from the VPC Service.** It adds certificate rotation for a loopback hop
  and does not cover the client address.
- **Durable Object for global limits.** Exact, but adds state and quota use. The
  single gateway already enforces an exact limit.
