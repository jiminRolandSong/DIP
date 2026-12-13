# Working on DIP

## Current boundary

Phase 0 permits documentation work only. Wait for explicit project-owner approval before scaffolding, installing project dependencies, creating executable examples, migrations, containers, CI workflows or application code. After approval, record the agreed scope in [PLANS.md](PLANS.md) before starting the approved milestone.

## Engineering rules

- Read [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md) and [security](docs/SECURITY.md) before changing behavior. Record material boundary changes in a new ADR and update linked contracts.
- Keep vendor SQL inside adapters. Keep analysis independent of I/O. Pass explicit times, units, scope and quality into every rule.
- Never use company or customer inputs, including sanitized exports. Never commit secrets, local captures, volumes, model prompts with real data or connection strings.
- Observation must remain read-only. Only the isolated lab may change a target. Never add a general SQL execution endpoint.
- Pair each behavior change with relevant tests from the [test strategy](docs/TEST_STRATEGY.md). Include negative cases for privileges, gaps and false positives where applicable.
- Keep changes small. Report checks run, skipped checks and residual risks. No build or test commands exist in Phase 0. Add verified commands to README as tooling lands.
