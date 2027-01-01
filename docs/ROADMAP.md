# Roadmap and acceptance gates

[M29.15 desktop HTTPS rehearsal](M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.14 private beta](M29_14_PRIVATE_BETA.md) · Verify the Windows release before registration and review the exact candidate offline. Live enrollment remains on hold.

[M29.13 Windows validation](M29_13_WINDOWS.md) · Rehearse onboarding and recovery with synthetic fixtures. Private enrollment remains on hold.

[M29.11](M29_11_DESKTOP.md) adds native Windows setup alongside Ubuntu WSL2 and Docker Desktop. Verify real Windows user journeys before release.

[M29.10](M29_10_PRIVATE_CLOUD.md) prioritizes Agent-only cloud SaaS onboarding. Gate M30 on private beta acceptance, actual cost and security review.

[M29.9](M29_9_ONBOARDING.md) covers guided private onboarding before a separately approved reliability trial.

[M29.6](M29_6_MEASURED.md) precedes M30. Validate synthetic measurement quality, cost and rollout safety before the extended stability trial.

Proceed in order, one developer and one vertical slice at a time. [Test protocols](TEST_STRATEGY.md) define the measurements. R7 applies throughout.

| Milestone | Deliverable | Pass when |
|---|---|---|
| M0 · Review | Design package | Twelve requested documents exist, local links resolve and the owner explicitly approves the scope. Approved for M1. |
| M1 · Safe connection | R1, R8. Compose lab, Actions CI, Railway image and deployment plan, repository migrations, probe and health endpoint | A clean setup reaches health. Observer write and DDL attempts fail. Extension present, absent and restricted profiles have distinct capability results. Fake adapter requires no core changes. Record the minimum lab grants. |
| M2 · Reliable history | R2. Poller, persistence and metric reads | Ten minutes at default cadence produce 40 unique healthy slots in a controlled run. Duplicate writer, timeout, restart and outage tests show no overlap, false zeros or duplicate samples. Retention preserves evidence integrity. |
| M2.5 · Railway preparation | R1, R2, R7. PostgreSQL 18 and 16, private bootstrap | Both disposable labs pass migrations, probe profiles, permissions, recovery and persistence. Hosted rollout remains separate. |
| M3 · Explainable analysis | R3, R4, R8. Ranking, rules and finding API | Hand-calculated fixtures match rates and weighted means. Slowdown, volume, lock and abstention cases pass. Crash replay produces identical findings once. Every evidence reference resolves. |
| M4 · Reproducible experiments | R5. Bounded lab runner and measurement report | Three seeded repetitions meet the scenario checks. Wrong destinations fail closed. Recovery leaves no holder. Publish overhead, latency and storage measurements and meet R2 collection budgets from requirements. |
| M5 · Local MVP | R6. Dashboard, CI and setup guide | A fresh checkout completes the investigation from README. Browser tests cover normal, stale and restricted views. API latency budget passes. CI passes with synthetic inputs and leak checks. |
| M6 · Optional explanation | R9. Opt-in evidence summaries | Grounding tests reject invented references and numbers. Offline, timeout and invalid replies all preserve deterministic output. No raw SQL or credentials leave the process. |
| M7 · Optional expansion | One additional adapter or operations integration selected by evidence | For another engine, pass adapter contracts and replay comparable fixtures unchanged. For operations, demonstrate one actionable collector alert, bounded label counts and unchanged MVP budgets. |
| M8 · Dual collection | PostgreSQL plus MySQL 8.4 | Independent slots, TLS, denied SQL text and writes, switchable targets. |
| M9 · Plan lab | Synthetic MySQL equality filter | Compare scan and lookup estimates, repeated timings and equal results without retaining SQL. |
| M10 · Statistical outlook | 15-second projection and anomaly indicator | Hold out current observation, isolate spikes, abstain on gaps and resets. |
| M11 · Local DBA Copilot | Optional inference on verified rates | Constrained response, cited samples, no external inference, fallback and abstention. |
| M12 · Local accounts | Issue, rotate, list and revoke scoped tokens | Deny anonymous telemetry and wrong-target reads. Revocation works without restart. |
| M13 · Cloud operator | R10. Authenticated dashboard, release staging and migration checks | TLS lab passes login, advancing history, logout and rollback guards. Hosted acceptance separately requires verified recovery and 24 hours of independent collection. |
| M14 · Workspace accounts | R11. Isolated signup, login and organization identity | Two same-name organizations remain distinct. Deny forged scope, expired sessions and direct base-table access. |
| M15 · Outbound agent | R7, R12. Private PostgreSQL sampling, authenticated HTTPS ingest | Verify TLS, replay rejection, isolation across owners, scoped reads and revocation in the synthetic lab. |
| M16 · Installation enrollment | R7, R13. Owner-managed PostgreSQL aliases and tokens | Issue a token once, connect a local agent, rotate, revoke and reject foreign or stale changes. |
| M16.1 · Live status | R14. Independent heartbeat and poll quality | DB failure still reports a reason. Legacy installations remain unmonitored. |
| M16.2 · Delivery | R14. SQLite spool and replay | Restart, overflow, conflicting identities and authorization failures are covered. |
| M16.3 · History | R14. Scoped UTC ranges and rates | Reject foreign access and cursor reuse. Abstain on discontinuities. |
| M17 · Alert management | R15. Owner policy, evaluation and inbox | Verify three rules, duplicate suppression, mute, acknowledgement, recovery and retirement. |
| M17.1–17.2 · Agent engines | R16. PostgreSQL wait classes and MySQL 8.4 | Verify TLS delivery and reject engine changes. |

M5 is the release boundary. M6 and M7 are independent. Revisit failed budgets with measured evidence and document any approved target changes before declaring a pass.

Continuous hosting is a separate operational gate under [ADR 0002](adr/0002-cloud.md). M1 prepares configuration only. Before activating Railway, obtain cost approval and complete the [private deployment checks](DEPLOYMENT.md), including operation with the laptop offline.

## M18 · R17 · Workspace query diagnosis

1. M18.1 Collect and transmit pseudonymous query counters.
2. M18.2 Adapt organization-scoped telemetry to the existing analysis engine.
3. M18.3 Rank load and distinguish slowdown, volume and possible contention.
4. M18.4 Show cited Copilot guidance in the workspace.
5. M18.5 Measure diagnosis and evidence selection on synthetic incidents.

## M19 · R18 · Remote Agent

[Remote profile and recovery](AGENT_INSTALL.md) · Docker network rehearsal only.

## M20 · Release preparation
[Static package and launch gates](RELEASE.md). Live launch remains on hold.

These are planning targets. Each implementation and hosted release needs its own scope decision.

## M21 · Workload validation

[pgbench, public Iris aggregation and Sysbench](M21_BENCHMARKS.md) verify
agent delivery with bounded workloads. Keep labeled diagnostic fixtures
separate. Longer repeated runs and independent site trials remain open.

## M22 · Remote connectivity and recovery

[Rehearse a sustained outage](M22_NETWORK_KO.md) on internal bridges.
Require independent site evidence before staging. The local report always
identifies a single Docker host. No changes to third-party projects.

## M23 · Staging

1. [Private HTTPS gateway rehearsal](M23_STAGING_KO.md) with disposable telemetry.
2. Independent site trial after approval.
3. Separate Railway staging integration after review of site evidence and cost.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

A–C cover connection configuration, migration and capacity rehearsal. Provider validation and independent network delivery remain open.

## M23.2 F · [Private receiver](M23_RECEIVER_KO.md)

Local preparation only. Live pooler, restore, private deployment, gateway and independent sites remain outstanding.

## M23.2 · [Synthetic live gateway](M23_GATEWAY_KO.md)

Local live gateway rehearsal precedes provider checks, external access approval and independent site tests.

## M23.3 · [Cloudflare ingress](M23_CLOUDFLARE_KO.md)

Implementation and local rehearsal only. Independent review, outbound UDP
from Railway, provider log checks, cost approval and deployment remain open.

## M23.4 · [Hosted agent and workload](M23_HOSTED_AGENT_KO.md)

Implementation and local rehearsal only. Independent review, hosted resources,
retention scheduling, provider checks, spending and every hosted workload start
remain open. The [cost model](M23_COST_MODEL.md) targets USD 15 a month in total.

## M23.5 · Bounded staging verification

See [trial evidence](experiments/M23_5_24H_REPORT.md) and
[paired retention](adr/0025-demo-counter-pairs.md). Require attribution of
volume growth, independent recovery evidence and a verified all-service
budget before unattended operation. The proposed M24–M30 sequence is
PostgreSQL installation, invitation onboarding, metric history, sessions
and locks, incident replay and notifications, grounded reports, then a
14-day reliability gate. Each milestone requires separate scope approval.

## M24 · Local PostgreSQL preview

[Connection and setup](M24_LOCAL_PREFLIGHT.md) and [offline signed update
drills](M24_UPDATES.md) use disposable targets. Review bootstrap trust,
signing custody and independent-site recovery before customer release.

## M25 · Invitation-based onboarding

Accept the [local preview](M25_WORKSPACE.md) when one operator can create an owner, invite and disable a viewer, register an alias and observe the first sample without giving target credentials to the workspace. Hosted onboarding remains pending.

## M25.5 · Private workspace

Require an isolated PC-to-private-workspace rehearsal before a separately approved provider smoke test. See [the gates](M25_5_CLOUD.md).

## M26 · Database health

Accept read-only database health when both owner and viewer can inspect sparse size readings and interval metrics without crossing discontinuities. See [M26](M26_HEALTH.md).

## M27 · Session evidence

Validate [session and lock evidence](M27_SESSIONS.md) using synthetic contention without adding runtime privileges. Live verification remains subject to the existing deployment gates.

## M28 · Incident replay

Review [private replay](M28_REPLAY.md) and false-positive controls before using incident evidence for explanations.

## M29 · Weekly reports and evidence review

Verify [consented external review and weekly reporting](M29_BRIEFING.md) before a separately approved stability trial.

## M29.5 · Public feature tour

[Explore the public feature tour](M29_5_SHOWCASE.md) and verify the selected release separately from the private Workspace.
