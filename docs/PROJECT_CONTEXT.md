# DIP project context

[M29.12](M29_12_BETA.md) · Private onboarding starts at the invitation landing. Keep the public synthetic demo separate.

[M29.11](M29_11_DESKTOP.md) targets Windows x64, WSL2 and Docker Desktop with a shared outbound Agent. WSL is optional for Windows-hosted databases.

The owner chose cloud SaaS as the primary product. Users join a hosted private Workspace and install only the Agent locally. Keep the full local stack for optional synthetic tests. See [ADR 0038](adr/0038-private-cloud-first.md).

[M29.6](M29_6_MEASURED.md) connects six more hosted tabs to the existing synthetic feed. Private records, mutations and provider calls stay outside the public site.

[M29.5](M29_5_SHOWCASE.md) reuses the M29 public feed. Browser simulations are independent of private Workspace data.

[M29](M29_BRIEFING.md) adds private evidence guides and an on-demand weekly summary. The public overview continues to consume the same synthetic feed.

[M28](M28_REPLAY.md) correlates incident state with retained M26 and M27 observations. Private labs only.

[M27](M27_SESSIONS.md) projects PostgreSQL session aggregates and sample-local lock relationships from private history. Default observer permissions remain unchanged.

[M26](M26_HEALTH.md) adds private PostgreSQL health without a managed schema change. Provider deployment remains on hold.

[M25.5](M25_5_CLOUD.md) separates PC collection from workspace hosting in a local TLS rehearsal. The public demo remains independent.

The [M25 workspace](M25_WORKSPACE.md) is local to one computer. It uses the M24 agent and a separate fresh synthetic tenant store.

Start with [the handoff](SESSION_HANDOFF.md) for the current trial and
[open issues](KNOWN_ISSUES.md) for unresolved questions. The [roadmap](ROADMAP.md)
defines milestone acceptance. [PLANS.md](../PLANS.md) records the experiments.

## The question behind the product

When database load rises, did calls become more frequent or more expensive?
DIP compares a complete minute against the previous five, ranks query groups
and links findings to samples. Missing observations and insufficient privileges
can make a diagnosis inconclusive. Preserve that uncertainty in the UI.

## Why the system evolved

| Milestones | Design choice and reason |
|---|---|
| M1–M5 | Separate read-only PostgreSQL observation from telemetry writes. Persist history, test counter resets and replay, and make each finding traceable to a reproducible experiment. See [analysis](adr/0004-analysis.md). |
| M6–M13 | Add optional explanations, monitoring, MySQL experiments, forecasts and the local Copilot. Keep the [hosted operator dashboard](adr/0008-private-dashboard.md) private because it exposes operational data. |
| M14–M18 | Introduce organizations, scoped installation credentials, reliable outbound delivery, alerts and [query analysis](adr/0014-query-analysis.md). The target credentials stay with the agent. |
| M19–M22 | Package the [remote agent](adr/0015-remote.md) for installation outside the cloud service. Separate database and cloud trust, buffer interruptions in SQLite, and test performance and recovery on synthetic workloads. |
| M23 | Demonstrate measured activity without depending on a personal computer. A dedicated synthetic workload and a restricted public view let visitors inspect signals without access to the operator service. See [the public site decision](adr/0024-one-public-site.md). |

## Three surfaces with separate releases

| Surface | Data path | Release evidence |
|---|---|---|
| Original Railway production | Private DIP collector reads dip-target as observer and writes dip-telemetry as runtime. The setup job has a separate purpose and credentials. | Inspect the active DIP deployment, source revision and operator schema. See [deployment](DEPLOYMENT.md). |
| [Public staging](https://dip-ingress.dip-staging-741e6515.workers.dev/) | pgbench exercises a dedicated PostgreSQL target. The agent posts through a Cloudflare Worker and private tunnel to Railway ingress and receiver. Supabase stores accepted observations. | Verify each service image and Worker version separately. The gateway builds its public view in memory from accepted events. |
| [Offline walkthrough](https://jiminrolandsong.github.io/DIP/) | Static worked examples and installation previews. | GitHub Pages deployment. It cannot establish live collector health. |

The operator telemetry schema at M3 uses revision `0004`. Staging uses the
separate `tenancy` migration chain at `t007`. These are independent stores.
Never point the staging installer at operator telemetry. The public demo has
no dependency on upgrading the original production collector.

Keep the [security requirements](SECURITY.md) in force. The optional statistics
grant in [ADR 0022](adr/0022-hosted-agent-workload.md) applies only to the
isolated synthetic target. Keep real credentials, identifiers, logs and private
operator evidence outside Git.
