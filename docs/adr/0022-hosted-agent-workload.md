# 0022 · Run the demo agent and a real workload against an isolated target

Implemented and rehearsed locally on 2026-12-25. Nothing is deployed. Each
hosted resource, its cost and every workload start need separate approval.
[ADR 0048](0048-ordinary-databases.md) later allows owner opt-in on customer databases.

## Context

The live view needs an agent that does not depend on a personal computer, and
measurements that come from SQL a real PostgreSQL engine executed. The owner
set a planning target of USD 15 a month for everything. Real data, production
services and public database ports stay out of scope.

## Decision

Add three private services to the existing Railway staging project.

```
dip-workload ── TLS verify-full, role workload ──▶ dip-demo-target (PostgreSQL 18)
dip-agent ───── TLS verify-full, role observer ──▶        │
    │                                              no public port, no volume
    └── HTTPS ▶ Worker ▶ dip-ingress ▶ dip-receiver ▶ telemetry store
```

### A dedicated target, not the existing one

| Option | Result |
|---|---|
| Reuse the synthetic PostgreSQL in the production project | Rejected. Railway private networks do not cross projects or environments, so reuse needs a public TCP proxy. It would also load a server that production uses |
| Move staging into the production project | Rejected. Shares variables, limits and blast radius |
| Stock Railway PostgreSQL in staging | Rejected. Its certificate does not name the private host, so verify-full fails |
| Own image in staging | Chosen. Fixed base digest, own certificate, own access rules |

The target has no volume. All data is synthetic and rebuilt after a redeploy,
which bounds storage and removes the backup cost. A new instance starts a new
counter epoch, and no rate crosses it.

### Three services, not one

One container for agent and generator would save roughly one small Python
process, below USD 0.70 a month. It would also place the write password
beside the installation token and the observer password, and make a workload
crash stop observation. Keep them apart. No service holds another's secret, and
each refuses to start when it finds one. The target stores SCRAM verifiers, so
even its environment contains no usable password.

### Hosted agent

dip.hosted only translates environment variables. Collection, the SQLite spool,
retry and delivery remain in dip.agent and dip.remote.

- **Root for one step.** Railway mounts volumes as root. With RAILWAY_RUN_UID=0
  the process claims the mount, then drops groups, group and user to 10001
  before it opens a connection. The image default is non-root.
- **Provider pages are not answers.** The Worker adds `X-DIP-Ingress: 1`. The
  agent treats any reply without it as 503. A Cloudflare error page can
  therefore no longer retire a credential with 403 or discard a sample with
  404. This closes a gap listed in ADR 0021. The header is not authentication.
  TLS verification of the public host is.
- **Exit codes.** Zero only for a requested stop. Revocation exits with 1.
  Limit platform restarts, so that a revoked agent does not loop.

### Workload

pgbench runs one transaction shape in every phase, so query groups stay
comparable. Only the rate, the work per call and the number of contended rows
change. A UTC calendar selects the phase, which makes a restart continue the
schedule. Seeds are deterministic. Timing is not.

| Limit | Value |
|---|---|
| Offered rate | 10 transactions a second, hard cap 20 |
| Clients | 4 at most. The role allows 6 connections |
| Disturbance | 5 minutes at most per phase |
| Statement and lock timeout | 8 s and 5 s |
| Database size | Stops at 256 MB, hard cap 1 GB |
| Total run time | Optional limit in hours, counted from each process start |
| Deadline | Optional UTC time. A restart cannot extend it |

It is off until DIP_WORKLOAD_ENABLED is exactly 1. The host name is a constant.
Before each phase it proves the cluster name, database, role, absence of
privileges, TLS, absence of telemetry tables and the matching demo identity.
It reads `demo.control.enabled` every second and cannot change it. Losing that
connection stops the load too.

### Statistics visibility: one bounded exception

SECURITY.md forbids pg_read_all_stats for hosted observers. Without it the
target reports only transaction counters. Sessions, waits and other roles'
query statistics are hidden. On 2026-12-25 the owner approved an exception with
these conditions.

| Condition | Enforcement |
|---|---|
| Only the isolated synthetic M23.4 cluster | The grant exists in deploy/target/target.sql only. A test scans the repository for others. The image starts only as staging `dip-demo-target` |
| Off by default, explicit opt-in | DIP_OBSERVER_STATS must be exactly 1 when the cluster is created. Other values stop the start |
| Never production, Supabase, customer or personal project databases | No code path can apply it to an existing database. The agent never grants anything |
| No raw SQL or sensitive data leaves | The adapter does not select query text. Groups are keyed hashes. The lab scans output |
| No write or administrator right | `SET FALSE`, no admin option, read-only default, no table privileges |
| Revocation and restricted mode tested | The lab revokes it live, checks that dependent values become unknown, then restores it |

Risks that remain: the observer can read all query text and session details in
this cluster, so a stolen observer password exposes the synthetic SQL. A future
operator could put real data in the cluster and widen what the grant reveals.
Doing so ends this exception. Any other target needs its own decision.

### Live view

This amends ADR 0019. The ingress keeps 64 accepted samples in memory and shows
40. It adds transaction rates, mean statement time and rule signals, all
computed by the existing history and analysis code from accepted samples. It
adds agent status, queue length and drops from the heartbeat. A missing,
restricted or incomparable value is null, never zero. The scheduled phase is
labelled as a plan. It comes from configuration, not from measurement, and is
absent unless configured. No identifier, group hash, SQL or host is included.

The page now polls every 15 seconds, the sampling interval, instead of 5. It
stops while hidden and backs off to 60 seconds after failures.

## Consequences

- The rules compare one minute with the previous five. A disturbance
  showed within 30 seconds in the local run. Six quiet minutes must follow
  before the next one can be judged. Leaving idle also reports more calls.
- The cost model is in [M23_COST_MODEL.md](../M23_COST_MODEL.md).
- The receiver has no retention job. Continuous operation needs one, because
  the store otherwise grows until it reaches its limit.
- The target certificate has a fixed lifetime. Expiry stops the agent and the
  generator, visibly, until an operator replaces it.

## Alternatives

- **Synthetic telemetry instead of SQL.** Rejected by the owner. It would test
  the pipeline and say nothing about diagnosis.
- **pg_monitor.** Broader than needed.
- **Security definer functions for selected statistics.** Narrower, but they
  need a second collector path and new SQL to maintain. Reconsider this for any
  target that is not disposable.
- **A sleeping service.** Railway can sleep idle services, but an agent that
  polls every 15 seconds never idles.
