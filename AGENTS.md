# Working on DIP

## Current boundary

M16.1 through M19.5 are approved for isolated remote agent, history, in-app alert and evidence-based Copilot development and synthetic validation. Production rollout remains separate. Keep work within the owner-approved scope in [PLANS.md](PLANS.md). Obtain approval before further milestones or provisioning infrastructure.

Local release preparation, isolated M21 benchmarks, the disposable M22 network rehearsal and local M23.1 gateway preparation are in scope. The only external input allowed for the benchmark is the pinned public Iris flower measurements. No launch or provisioning.

## Engineering rules

- Read [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md) and [security](docs/SECURITY.md) before changing behavior. Record material boundary changes in a new ADR and update linked contracts.
- Keep vendor SQL inside adapters. Keep analysis independent of I/O. Pass explicit times, units, scope and quality into every rule.
- Never use company or customer inputs, including sanitized exports. Never commit secrets, local captures, volumes, model prompts with real data or connection strings.
- Observation must remain read-only. Only the isolated lab may change a target. Never add a general SQL execution endpoint.
- Pair each behavior change with relevant tests from the [test strategy](docs/TEST_STRATEGY.md). Include negative cases for privileges, gaps and false positives where applicable.
- Keep changes small. Report checks run, skipped checks and residual risks. Keep the verified commands in README current.
