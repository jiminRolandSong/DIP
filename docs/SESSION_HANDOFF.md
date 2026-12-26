# Session handoff

**Reviewed source** — main at 1d8a3b7 after PR #49.
The owner reports the bounded workload stopped. See the [trial follow-up](experiments/M23_5_24H_REPORT.md)
for the synthetic alert regression, storage experiment and outstanding checks.
Next, reconcile the 5,794 reported samples and distinguish agent file growth
from filesystem usage. Provider state still requires independent verification.

Read [AGENTS.md](../AGENTS.md), [project context](PROJECT_CONTEXT.md) and
[open issues](KNOWN_ISSUES.md). Check the current branch, uncommitted work,
open PRs and latest main before starting. Use English for GitHub work and
Korean for owner updates. Preserve existing Korean operator guides.

## Next task · close the bounded M23.5 trial

The approved window covers at most 24 hours of synthetic pgbench. The trial
record reports a surge, slower calls and lock contention. Start and end times,
full-day coverage, recovery and final cost remain unverified here.

1. Read the protected start receipt, original UTC deadline and Railway restart
   history first. If timing is unclear, flag it immediately. Do not restart,
   extend, redeploy or initiate another run to obtain missing evidence.
2. Record deployed revisions for the Worker, ingress, receiver, target, agent
   and workload. PRs #43–47 changed the public site and feed. #48 updated the
   checker and added a fixed deadline. A merge does not update an existing job.
3. During an active run, use the [live check](M23_LIVE_KO.md). Compare with
   read-only, scoped Supabase aggregates. An uninterrupted 24 hours at 15-second
   cadence gives 5,760 expected slots. Use the actual interval for partial runs.
4. Report observed time coverage, missed slots, recovery, resource use and
   monthly projection. Record which services stopped and which remain billable.
   Keep only sanitized summaries in the repository.

## Original Railway operator service

Use read-only checks in the original production project. Inspect DIP's active
deployment, build source, branch connection and automatic deployment setting.
Check dip-setup separately. The owner previously reported pausing automatic
deployments. Verify current settings before relying on that report.

Record collector freshness, readiness, schema revision and volume ownership.
Determine whether anyone still depends on this history. Present keep, upgrade
or retire options to the owner with measured costs and a verified backup and
restore plan before any change. Do not reconnect main, rerun bootstrap,
expose the operator service or remove volumes as part of the staging trial.

## Boundaries for the next session

Keep merges and infrastructure decisions with the owner. The bounded trial
does not authorize continuous operation, scheduled deletion, production
changes or M24. Update this handoff with the reviewed SHA, evidence and next
decision when work changes hands. Do not copy chat transcripts or secrets.
