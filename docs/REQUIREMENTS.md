# Requirements

[ADR 0044](adr/0044-private-assignment.md) · Require reviewed store and release assignments for the private hostname.

[ADR 0043](adr/0043-demo-clock.md) · Only the public synthetic projection can recover local rates during clock divergence. Preserve strict private checks. [ADR 0049](adr/0049-steady-clock-offset.md) lets its incident rules run under a steady offset.

[ADR 0042](adr/0042-dipcloud-origins.md) · Keep the static homepage isolated. Only app.dipcloud.dev may serve as a Workspace host within the zone.

[M29.15 desktop HTTPS rehearsal](M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.12](M29_12_BETA.md) · Check a selected loopback listener without network probes. Count fresh samples only for matching revisions.

[M29.11](M29_11_DESKTOP.md) separates a local probe, first submission and ongoing monitoring. Never switch operating systems automatically.

[M29.10](M29_10_PRIVATE_CLOUD.md) requires owner-only signed download, local observer configuration, outbound TLS delivery and a fresh scoped receipt. A viewer cannot enroll or manage an Agent.

These are proposed acceptance targets. See the [roadmap](ROADMAP.md) for sequencing and [test strategy](TEST_STRATEGY.md) for measurement.

| ID | Observable behavior | Gate |
|---|---|---|
| R1 | Probe one configured PostgreSQL 16 or 18 database and report capabilities, scope and reasons for missing metrics. No setup writes by the observer. | M1 |
| R2 | Sample every 15 seconds by default, persist UTC history and distinguish zero, stale, unavailable and partial data. Recover from outages without overlapping polls. | M2 |
| R3 | Rank comparable statement groups by interval execution time, show calls, rate and weighted mean, and distinguish increased volume from slower calls. | M3 |
| R4 | Produce reproducible findings with versioned rules, measured evidence, competing explanations and a safe next check. Abstain on inadequate evidence. | M3 |
| R5 | Reproduce baseline, volume and contention runs in an isolated disposable lab with recorded settings and recovery. | M4 |
| R6 | Serve documented read-only HTTP resources and a dashboard linking freshness, trends, rankings and finding evidence for the same window. | M5 |
| R7 | Use synthetic data only, separate credentials and bounded access. Exclude SQL text, literals and secrets throughout. | All |
| R8 | Keep core analysis engine-neutral. Demonstrate a second capability profile with a fake adapter. | M1, M3 |
| R9 | Optional AI can explain existing findings with evidence references and deterministic fallback. | M6 |

## Operational budgets

For the [reference workload](TEST_STRATEGY.md), aim for p95 poll duration below 3 seconds, under 5% median throughput loss, and p95 below 500 ms for local one-hour API reads. Keep seven days of history by default. These are lab goals, with no availability guarantee.

A sample becomes stale after 30 seconds without fresh usable data for that metric. Show last success and the latest failure independently. A fresh heartbeat cannot make missing statement evidence current.

## Outside MVP

M8–M12 extend the local synthetic lab to two fixed targets, scoped accounts, aggregate plan comparisons, projections and optional offline inference. See [ADR 0007](adr/0007-local-multi-engine.md). Public API exposure, arbitrary SQL, raw plan capture, per-call percentiles, host tracing and paging integrations remain deferred. Continuous private hosting must meet the [deployment gates](DEPLOYMENT.md).

## M13 operator release

R10 requires a gated mobile HTTPS dashboard for one operator, session
revocation, advancing synthetic PostgreSQL history and reproducible release
staging. Validate on isolated infrastructure before the separate hosted
acceptance checks in [deployment](DEPLOYMENT.md).

## M14 workspace identity

R11 requires synthetic registration, login and revocable sessions. Assign
each owner a fresh organization even when display names match. Resolve
identity entirely from the session. No existing target, sample, account
directory or dashboard API may become accessible through signup.

## M15 outbound agent

R12 requires a read-only PostgreSQL agent with no inbound listener. Send
only a UTC slot and cumulative commit and rollback counts over verified
HTTPS. Reject invalid or revoked tokens, forged scope, stale or future
slots, duplicates and out-of-order submissions. Ensure concurrent retries
store at most one row per installation and slot. An owner session can
read only the latest counters of its own active installations.

## M16 enrollment

R13 lets a signed-in owner register an installation by alias, receive a
one-time token display, see sample freshness, rotate the credential and
revoke the installation. No DB connection string, DB password or external
organization selector is accepted. Old credentials and stale mutation
forms must fail after rotation. Revocation must block further submissions.

## Agent reliability and alerts

R14 requires independent authenticated status and sample paths, bounded
durable delivery, scoped recent history and a reason for missing rates.
R15 requires background evaluation of signal loss, observation failure
and delivery delay. Preserve owner isolation, policy version checks,
distinct acknowledgement and recovery, muting and a durable in-app inbox.
A missing signal alone cannot establish database failure.

## R16 · Engine-specific signals

Count active PostgreSQL waits by Lock, IO, LWLock and remaining non-null
types at poll time. Never infer duration. Show MySQL explicit server command
counts separately and leave unsupported activity unknown.

## R17 · Query diagnosis

Only owners may rank comparable groups within their installation revision.
Report uncertainty, alternatives, next checks, units and source samples.
Do not accept SQL or allow model output to introduce diagnoses or values.
Test true signals, near misses and failures on labelled synthetic windows.

## R18 · Remote profile

Use independent verified HTTPS and database trust, a dedicated observer,
installation-scoped revocation and per-organization delivery limits.
Retain the private spool across compatible container replacements.
See the [two-network acceptance plan](M19_REMOTE_KO.md).

M25 requires invitation-only local signup, a single owner, read-only viewers, immediate access checks, owner-managed installation tokens and a visible first sample. See [ADR 0028](adr/0028-personal-workspace.md).

## M25.5 · Private workspace

An owner can connect a synthetic shop without installing the workspace on the PC. The viewer can read history until disabled. Revoked tokens must fail at the private receiver.

## M26 · Database health

The [M26 readings](M26_HEALTH.md) distinguish missing, stale, failed and idle samples. Database connections and the server connection setting have different scopes.

## M27 · Session evidence

Report visible client states, statements and transactions lasting at least 60 seconds, sampled lock wait times and direct blockers. Preserve restricted, incomplete, missing and stale states. See [M27](M27_SESSIONS.md).

## M28 · Incident replay

[Replay](M28_REPLAY.md) must separate incident transitions from delivery, expose missing evidence, suppress unsupported comparisons and require sustained database-wide lock waits for alerts.

## M29 · Weekly reports and evidence review

[Weekly reporting](M29_BRIEFING.md) must distinguish gaps from failed polls. External review requires fresh consent, verified evidence and deterministic fallback. The public dashboard must preserve polling limits.

[ADR 0045](adr/0045-light-demo.md) limits synthetic light reads and distinguishes verified quiet intervals from missing measurements.
