# Session handoff

[M29.20 rollout record](M29_20_PRIVATE_BETA.md) · app.dipcloud.dev is online, empty and closed to signup.

[Private staging deployment](PRIVATE_DEPLOYMENT.md) · M29.20.1 to M29.20.5 approved on January 3, 2027. Signup, signing and personal databases remain on hold. Total ceiling USD 20 a month.

[Continuous public demo](adr/0047-continuous-demo.md) · The owner approved a fresh synthetic connection with scoped hourly cleanup. Hosted steps follow the merge.

[M29.18 and M29.19](M29_18_19.md) · Private deployment, Windows GUI acceptance and signing remain pending.

[M29.17 demo clock investigation](M29_17_CLOCK.md) · Offline fix only. Host diagnosis and rollout are pending.

[DIP Cloud release checks](DIPCLOUD.md) · Homepage prepared offline. Private enrollment and Windows acceptance remain pending.

[M29.16 first owner setup](M29_13_WINDOWS.md#m2916--first-owner-acceptance) · Test the local connection before token entry. Windows 11 acceptance and release approval remain open.

[M29.15 desktop HTTPS rehearsal](M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.14 private beta](M29_14_PRIVATE_BETA.md) · Verify the Windows release before registration and review the exact candidate offline. Live enrollment remains on hold.

[M29.13 Windows validation](M29_13_WINDOWS.md) · Rehearse onboarding and recovery with synthetic fixtures. Private enrollment remains on hold.

[M29.12](M29_12_BETA.md) · After #71, rehearse the signed-download path and bounded beta offline. Next verify Windows 11 with synthetic targets, confirm trial shutdown and review total cost. No private rollout yet.

After #70, [M29.11](M29_11_DESKTOP.md) adds a Windows runtime, Docker Desktop loopback and WSL2 choices. Verify the GUI on Windows 11 before signing or distribution. The private cloud remains undeployed.

[M29.10](M29_10_PRIVATE_CLOUD.md) follows #69. The primary product is cloud SaaS with an outbound Agent. Next verify Windows setup and WSL2 transport on a synthetic fixture, then review signed distribution, isolation and total cost before requesting any rollout. No personal endpoint is live.

After #66, [M29.9](M29_9_ONBOARDING.md) adds local setup and owner verification. No personal DB, hosted rollout or staging changes are included.

After #65, the owner approved [M29.8](M29_8_CRON.md) within included usage. Verify the separate Worker secret and consecutive timestamps before declaring delivery healthy. Preserve the trial.

PR #63 merged at 3b0a28a. [M29.7](M29_7_PLATFORM.md) adds a separate metrics sender. No live submission, deployment, database role creation or schedule is included.

PR #62 merged at 864d88a. [M29.6](M29_6_MEASURED.md) is prepared for review only. Preserve the bounded week. Verify Receiver compatibility, capacity and actual trial completion before seeking deployment approval.

PR #61 merged at 1b5c36d. [M29.5](M29_5_SHOWCASE.md) expands the public menu and synthetic scenarios. The Worker and offline publication remain separate, approval-gated steps.

PR #60 merged at 78486a5. [M29](M29_BRIEFING.md) prepares on-demand weekly reports, external review and a new public overview. No new hosted changes, key setup, paid requests or public deployment. Preserve the bounded trial.

PR #59 merged at 199ea68. [M28](M28_REPLAY.md) adds private replay. The new rule requires an empty personal bootstrap or a future reviewed upgrade. Preserve existing stores and the staging trial.

PR #58 merged at 1d659b5. [M27](M27_SESSIONS.md) adds optional private session evidence. Review the limits and upgrade order before a separately approved rollout. Preserve the bounded trial and all existing provider resources.

PR #57 merged at 5b4070f. [M26 health](M26_HEALTH.md) uses the M25.5 private path. Check actual trial completion, isolation, costs and reader compatibility before any rollout. The public demo remains separate.

PR #56 merged at 918cbe1. [M25.5](M25_5_CLOUD.md) prepares a PC shop and remote workspace. Verify the trial finish, isolation plan and total budget before requesting approval for live changes. No personal endpoint has been deployed.

PR #55 merged at d50e12b. M25 adds [local onboarding](M25_WORKSPACE.md). Next, verify the owner and viewer flow on the operator PC. Keep the separate bounded week unchanged.

**Earlier staging evidence** — main at de86ee4 after PR #54. Railway recorded one
finished event and workload VM shutdown at 11:28 UTC on Dec 26. Collection
continued. See PR #52 for 5,760 distinct aligned slots and PR #51 for
capacity. See the week report for paired volume measurements.
Do not enable retention on this existing installation. See ADR 0025.

Read [AGENTS.md](../AGENTS.md), [project context](PROJECT_CONTEXT.md) and
[open issues](KNOWN_ISSUES.md). Check the current branch, uncommitted work,
open PRs and latest main before starting. Use English for GitHub work and
Korean for owner updates. Preserve existing Korean operator guides.

## Next task · verify the separate bounded week

The original 24-hour run is complete. The owner continued a separate
[bounded week](experiments/M23_5_WEEK.md) with read-only monitoring.
Check actual finish against the expected Jan 2 deadline. SSH measurements
are recorded in the week report. Provider accounting is unresolved. No extension or redeployment.
M24 is limited to the [local preview](M24_LOCAL_PREFLIGHT.md).

1. Read the protected start receipt, original UTC deadline and Railway restart
   history first. If timing is unclear, flag it immediately. Do not restart,
   extend, redeploy or initiate another run to obtain missing evidence.
2. Record deployed revisions for the Worker, ingress, receiver, target, agent
   and workload. PRs #43–47 changed the public site and feed. #48 updated the
   checker and added a fixed deadline. A merge does not update an existing job.
3. During an active run, use the [live check](M23_LIVE_KO.md). Compare with
   read-only, scoped Supabase aggregates. Seven days at 15-second
   cadence give 40,320 expected slots. Use the actual interval for partial runs.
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
changes or customer deployment. Update this handoff with the reviewed SHA, evidence and next
decision when work changes hands. Do not copy chat transcripts or secrets.

## Release and capacity checks after #50

Production volume metrics around 13:45 UTC on Dec 26 show about 274 MB
for telemetry and 164 MB for target. No DIP log series was returned for
12:00–13:45. Verify health at the private endpoint before inferring activity.
Check both source triggers before merging, especially dip-setup on main.

At a constant 18.22 MB/day and about 32 MB currently allocated, the
400 MB warning is around 20 days away without cleanup. Check database
size and the agent volume daily during any approved operation. Escalate
unexpected growth immediately. The forecast is not a safety guarantee.
Do not use global cleanup or backdate enrollment. For a new stream use
ADR 0025 and recheck disk attribution, recovery and the cost ceiling.

M24.5 and M24.6 are a [local signed release rehearsal](M24_UPDATES.md).
No production signing key, deployment, real customer connection or update
of an existing installation is authorized. Keep the bounded week intact.

[Public demo activity and clock evidence](DEMO_LIGHT.md) · M29.17 rollout reported complete. Light mode remains offline.
