# Working on DIP

[M29.12](docs/M29_12_BETA.md) · Keep private beta checks offline. Signing, provisioning, distribution and live access need separate approval.

[M29.11](docs/M29_11_DESKTOP.md) adds native Windows, Ubuntu WSL2 and loopback Docker Desktop choices. Use isolated synthetic targets and keep release gates intact.

DIP is cloud SaaS first. Users install only the Agent beside their database. Keep local full-stack and Docker setups as optional test fixtures. Follow [M29.10](docs/M29_10_PRIVATE_CLOUD.md) for the private beta. Deployment, signing, distribution and personal DB access require separate approval.

[M29](docs/M29_BRIEFING.md) uses simulated provider calls in tests. Require per-request consent for outbound review. Keep paid calls and live rollout on hold.

[M28](docs/M28_REPLAY.md) covers private incident replay in isolated labs. Keep the personal bootstrap limited to empty stores.

M27 covers [private session and lock analysis](docs/M27_SESSIONS.md) in isolated synthetic tests. Keep the default observer restricted and all hosted changes on hold.

M26 covers [private PostgreSQL health](docs/M26_HEALTH.md) in isolated synthetic tests. Continue to require approval for hosted changes.

M25.5 authorizes code and isolated synthetic checks for the [private workspace](docs/M25_5_CLOUD.md). Live routing, provisioning, migrations and deployment still require approval.

M25 covers the [local invitation flow](docs/M25_WORKSPACE.md) and isolated synthetic shop only. Preserve the separate managed t007 chain and hosted boundary.

Read the [session handoff](docs/SESSION_HANDOFF.md) and
[project context](docs/PROJECT_CONTEXT.md) before resuming work.

## Current boundary

Milestones through M23.4 are merged to main. The owner approved the bounded M23.5 staging trials and the public site. Other hosted deployment remains on hold. All were built and validated with synthetic data only. M24.1–M24.6 cover local synthetic PostgreSQL tooling, offline signed updates and recovery tests. Production rollout remains separate. Keep work within the owner-approved scope in [PLANS.md](PLANS.md). Obtain approval before further milestones or provisioning infrastructure.

Local release preparation, isolated M21 benchmarks, the disposable M22 network rehearsal and the local M23.1 to M23.4 staging rehearsals are in scope. The Cloudflare ingress from M23.3 and the M23.4 hosted agent, target and workload run in dip-staging for the initial 24-hour trial and a separate owner-started bounded week. Read-only monitoring is approved for that week. Always-on operation, retention installation and scheduled cleanup are not approved. The only external input allowed for the benchmark is the pinned public Iris flower measurements. No launch or provisioning.

## Engineering rules

- Read [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md) and [security](docs/SECURITY.md) before changing behavior. Record material boundary changes in a new ADR and update linked contracts.
- Keep vendor SQL inside adapters. Keep analysis independent of I/O. Pass explicit times, units, scope and quality into every rule.
- Never use company or customer inputs, including sanitized exports. Never commit secrets, local captures, volumes, model prompts with real data or connection strings.
- Observation must remain read-only. Only the isolated lab and the bounded M23.4 workload may change a target, and only a dedicated synthetic one. [ADR 0022](docs/adr/0022-hosted-agent-workload.md) and [ADR 0048](docs/adr/0048-ordinary-databases.md) hold the only exceptions for pg_read_all_stats. Never add a general SQL execution endpoint.
- Pair each behavior change with relevant tests from the [test strategy](docs/TEST_STRATEGY.md). Include negative cases for privileges, gaps and false positives where applicable.
- Keep changes small. Report checks run, skipped checks and residual risks. Keep the verified commands in README current.
