# Execution plan

[Private staging deployment rehearsal](docs/PRIVATE_DEPLOYMENT.md) · Verify independent store assignments and costs before provisioning.

[M29.18 and M29.19](docs/M29_18_19.md) · Private store and release checks, Korean Windows setup and manual recovery.

[M29.17 demo clock investigation](docs/M29_17_CLOCK.md) · Keep the live trial unchanged.

[DIP Cloud release checks](docs/DIPCLOUD.md) · Review the homepage separately from private enrollment.

[M29.16 first owner setup](docs/M29_13_WINDOWS.md#m2916--first-owner-acceptance) · Test the local connection before token entry. Windows 11 acceptance and release approval remain open.

[M29.15 desktop HTTPS rehearsal](docs/M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.14 private beta](docs/M29_14_PRIVATE_BETA.md) · Verify the Windows release before registration and review the exact candidate offline. Live enrollment remains on hold.

[M29.13 Windows validation](docs/M29_13_WINDOWS.md) · Rehearse onboarding and recovery with synthetic fixtures. Private enrollment remains on hold.

[M29.12](docs/M29_12_BETA.md) · After #71, connect invitation login, owner setup, passive port checks, scoped delivery status and offline cost and release checks. Rehearse before requesting rollout.

## M29.20 · Private cloud beta

Provision the [isolated private services](docs/PRIVATE_DEPLOYMENT.md) at app.dipcloud.dev. Keep signup closed until the owner starts M29.20.6.

## M29.11 · Desktop locations

[One setup package](docs/M29_11_DESKTOP.md) for Windows, Ubuntu WSL2 and Docker Desktop. Test probes separately from enrollment and verify profile isolation.

## M29.10 · Cloud-first private beta

[Agent-only onboarding](docs/M29_10_PRIVATE_CLOUD.md) with invitation signup, Windows setup for Ubuntu WSL2, verified first receipt and tenant-scoped live monitoring. Validate with synthetic data. Keep hosted rollout on hold.

## M29.9 · Private first connection

Exercise [guided local setup](docs/M29_9_ONBOARDING.md), permission checks, sample receipt and recovery with temporary synthetic targets. Preserve all deployment gates.

## M29.8 · Scheduled public gauges

Limit the [one-minute staging exporter](docs/M29_8_CRON.md) to included usage and seven public gauges.

## M29.7 · Platform monitoring

Validate the [bounded exporter](docs/M29_7_PLATFORM.md) against the existing Grafana dashboard. Keep live submission and scheduling approval-gated.

## M29.6 · Measured public evidence

Connect the [synthetic staging projection](docs/M29_6_MEASURED.md) through the existing signed route. Limit validation to disposable labs. Preserve the bounded week and defer deployment.

## M29.5 · Public feature tour

Expand the [public and offline walkthroughs](docs/M29_5_SHOWCASE.md) with synchronized monitoring, investigation, intelligence, management and lab pages. Keep all real administration private.

## M29 · Private evidence and public overview

Add [weekly reports, consented external assistance and a synchronized public overview](docs/M29_BRIEFING.md). Test with synthetic inputs and mock providers only.

## M28 · Incident replay and notifications

Implement [M28.1 through M28.8](docs/M28_REPLAY.md) in the existing private workspace and test with isolated synthetic data.

## M27 · Sessions and locks

Cover active and idle sessions, long statements, long transactions, lock waits, blocker graphs, timing evidence, compact history and private UI. Verify security, scope, storage and probe cost in [isolated tests](docs/M27_SESSIONS.md).

## M26 · PostgreSQL health and history

Cover probe status, uptime, connections, TPS, buffer hits, size changes, deadlocks and temporary files. Verify bounded history, privacy and storage impact using the [M26 plan](docs/M26_HEALTH.md).

## M25.5 · Private workspace rehearsal

Exercise PC-only shop setup, invite redemption, TLS relay through the private receiver, tenant history and revocation. Leave the bounded trial and public routes unchanged. See [the rollout gates](docs/M25_5_CLOUD.md).

## M25 · Approved local onboarding

Cover owner bootstrap, login, expiring viewer codes, member access, installation enrollment, first sample, isolation checks and a local PostgreSQL 18 shop. See [operator steps](docs/M25_WORKSPACE.md). Hosted changes require separate approval.

**M23.5 · Trial follow-up after PR #49.** The owner approved the public site
and one bounded staging trial. See the [current handoff](docs/SESSION_HANDOFF.md)
and [open issues](docs/KNOWN_ISSUES.md) for outstanding verification.
The owner reports the workload stopped. Review the [trial report](docs/experiments/M23_5_24H_REPORT.md), test the idle recovery rule and isolate disk growth using read-only metadata. The original operator deployment remains separate. Continuous operation,
scheduled cleanup and M24 remain outside this scope.

The sections below are dated records. Each describes the state when its milestone was reviewed.

## M1 evidence and decision

R1, R7, R8. PostgreSQL 16.16 on a disposable cluster with pg_stat_statements preloaded. A separate workload login ran a ten-second sleep. With default visibility the observer saw null state, wait type and query ID for that backend. Granting pg_read_all_stats exposed active state, Timeout and a non-null ID. Revoked the grant. Keep restricted defaults. This verifies visibility only, not lock attribution.

A fresh Compose project migrated to 0001 and reached readiness. All 13 Pytest cases passed. Reapplying the migration was safe and Alembic found no drift. The API distinguished restricted, available, denied and absent statement statistics. Individual target and repository stops returned 503 and restarts restored 200. See [security](docs/SECURITY.md) for grants and [deployment](docs/DEPLOYMENT.md) for remaining cloud gates.

M1 merged. No continuous service has been provisioned. Record requirement IDs, fixture, results, unresolved risks and advancement decision for each future milestone against the [roadmap](docs/ROADMAP.md).

## M2 implementation plan (approved)

Scope covers R2 and R7. Preserve the M1 probe and restricted defaults. Use the [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md) and [acceptance gates](docs/ROADMAP.md). No analysis rules, dashboard, permanent statistics grants or hosting changes.

1. **Persistence and contracts.** Define immutable observations with UTC slots, monotonic elapsed time, process epoch, source generation, restart/reset markers, units and per-family quality. Migrate sample, database_point, query_group and group_point under migrator ownership. Enforce unique target/slot and generation-scoped group keys. Grant runtime only needed DML. Test upgrade, atomic rollback, retries after ambiguous commits and schema drift.
2. **Bounded collection.** Extend the adapter and fake with collect(deadline, capabilities). Use fixed read-only aggregate probes. Isolate optional statement statistics, exclude SQL text and mark missing visibility explicitly. Test restricted, absent and denied profiles. Measure statement scans at 100, 1,000 and 5,000 synthetic groups before choosing any cadence exception.
3. **Scheduling and recovery.** Run one lifespan-managed worker under a dedicated repository advisory lock. Stop on ownership loss. Schedule every 15 seconds on a monotonic clock, skip missed slots and enforce the 10-second cycle deadline with bounded retries. Reprobe after reconnect. Exercise two competing processes, forced timeout, clock changes, each database outage and restart during commit.
4. **Reads and retention.** Expose ordered /api/v1/metrics ranges, quality reasons, lag, last success and latest failure independently. Mark data stale after 30 seconds. Invalidate deltas across gaps, resets and scope changes. Prune seven-day history in bounded batches without deleting referenced inputs. Verify with synthetic clocks and boundary fixtures.
5. **Acceptance and stop.** Capture a ten-minute run with 40 unique healthy slots at default cadence. Separately document fault outcomes showing no overlaps, duplicate writes or false zeros. Verify retention, permission denials and leak checks. Record timing and storage growth, submit for review and stop before M3.

## M2 review record

The collector and HTTP API use the M1 observer. Revision 0002 adds history and 0003 limits runtime target updates. Validate with the disposable Compose suite and a separate ten-minute run. Record the measured slot count, timing, footprint and CI status in the M2 pull request. No automatic transition to M3.

PostgreSQL 16.16 statement scan experiment in Codex Cloud used a disposable preloaded cluster with pg_stat_statements.max set to 10,000. Seed distinct arithmetic expressions as workload, then pause workload traffic at each size. Count workload entries before timing five identical top-101 projections with pg_stat_statements(false) through local psql. Temporary pg_read_all_stats membership was revoked. Median wall times for 100, 1,000 and 5,000 entries were 0.390, 1.190 and 4.143 ms respectively. Keep the 15-second cadence. These isolated scan costs exclude ongoing workload contention, network latency and storage.

## M2.5 review record

Disposable PostgreSQL 16.16 and 18.7 clusters passed migration drift, privilege denial, outage recovery and restart checks. CI repeats the lab on both majors. Railway TLS, role provisioning and continuous collection remain unverified on the live services. Follow [the operator guide](docs/RAILWAY_KO.md) before rollout.

M2.5 follow-up automates completion of the partially configured dedicated Railway pair with an isolated operator job. No new infrastructure or live changes in this PR.

## M3 verification

Use synthetic arithmetic and negative fixtures, a rollback before the checkpoint commit, replay after completion, evidence expiry, least-privilege denials and HTTP detail resolution on both PostgreSQL versions. Verify optional workload absence and refusal of operator credentials in the API. Coordinate 0004 before API rollout. M4 experiments and hosted changes remain separate.

## M4 review record

R2 and R5 passed the [isolated reference run](docs/M4_REPORT.md).
Three repetitions per scenario reproduced the expected decisions with
complete recovery. Keep the current thresholds and cadence pending further
coverage measurements. Short holds and late groups can escape observation.
No migration or hosted change is needed. Stop for review before M5.

## M5 local review

R6 links the frozen UTC snapshot to ranked queries, group timelines and
stored finding evidence. Health refreshes independently. R7 keeps static
assets local and the opt-in investigation within the disposable M4 profile.
See README for fresh setup and reproduction. No hosted change or schema
migration. Hold at M5 for owner review.

On 2026-12-13 in Codex Cloud, the PostgreSQL 18.7 history fixture populated
4,032,000 synthetic points alongside a separate paced lab. First / warm p95
milliseconds for 100 warm default-page loopback requests per one-hour range
were 143.064 / 113.913 (metrics), 109.882 / 213.792 (queries), and
7.958 / 4.742 (findings). Removing 240 slots took 215.379 ms. A repository
EXPLAIN of the one-hour sample and group-point join selected group_point_pkey
and target_alias_key. No index changes justified by the 500 ms budget.
These figures exclude subsequent cursor pages and browser rendering.
The seven-day fixture contains no-match assessments. Exercise evidence
separately using the bounded lock scenario.

## M6 · R9 review

Implemented constrained on-device wording selection with offline rule output.
The separate public walkthrough uses only synthetic constants. The browser
suite exercises valid selection, invented numbers and references, unsupported
prose, unavailable models and timeout using a test double. Real device model
quality and a blinded user study remain unverified. Stop before M7.

## M7 · Operations and UI review

The optional local overlay monitors collector commits and scrape reachability.
The PG18 integration suite checks the actual Prometheus rule via the Grafana
viewer during target and API outages, including clearance after both recover.
The endpoint emits at most four application series without variable labels.
No changes to Railway, grants or schema. See ADR 0006 and the README runbook.

On 2026-12-13 the M4 reference protocol ran on the shared Codex Cloud machine
with the instrumented collector at 00eb3f6. Five concurrent unpaced PG18 pairs,
four clients per phase and 600 seconds per phase, yielded losses of −2.509%,
1.421%, −4.998%, 2.432% and −2.423%. Median −2.423% is within the 5% budget.
The negative result reflects scheduling noise. Some UI work shared the host.
Do not infer a speedup. All 200 enabled polls succeeded, pooled p95 494.822 ms.
The seven-day fixture returned one-hour warm first-page p95 of 104.186 ms for
metrics, 170.713 ms for rankings and 6.999 ms for findings. Pruning 240 slots
took 219.594 ms. As in M4, these are application benchmarks. The monitoring
containers and their resource consumption are outside the paired experiment.

Owner also approved a UI refresh. The synthetic demo and live dashboard share
a theme switch and identity. Only the demo contains scenario fixtures. The
public asset commit efd81ca derives from 94ac13b. Further expansion is pending
owner approval.

The initial Cloud monitoring run inherited an HTTP proxy, resulting in false
unhealthy checks and blocked Grafana data-source requests despite successful
scraping. Direct loopback health checks and an explicit Grafana bypass for
loopback and the internal Prometheus name keep these requests local.

## M8–M12 implementation and evidence

- M8 collected concurrently on synthetic PostgreSQL 16 and MySQL 8.4.13 with separate aliases, locks and sample IDs. The MySQL grant check rejected access to digest text, sampled query text and temporary table creation. Explicit statement counters came from the global statement summary because the tested global_status projection lacked Com_commit and Com_rollback.
- M9 used a separate temporary-table runner. One local 10,000-row run changed ALL to ref and 9,021 estimated rows to 10. Median round trips were 1.88 ms and 0.10 ms. A repeat estimated 9,840 and 10 rows with 2.28 ms and 0.10 ms medians. These warm observations exclude index construction, write costs and storage.
- M10 holds out the latest metric from a Theil–Sen trend. Flag absolute residuals above the largest of 3.5 times scaled median absolute residual, 10 percent of expected value and a one-event floor. Synthetic tests cover spikes, steady noise, linear trend, missing data, skew and reset. Real forecast accuracy remains unknown.
- M11 tested a real local SmolLM2 Q4 model through llama.cpp. A 390-pixel browser session showed insufficient data during warmup and then model-ranked observations citing five rate samples. No free-form answers or automated actions.
- M12 verified account scoping, token rotation and revocation on the running API. The GitHub multi-engine job starts from clean volumes without the optional model. No new migration, hosted service or public deployment.

Stop at M12. Remote authentication, general-purpose plan ingestion and additional engines require separate design and review.

## M13 implementation evidence

Added the single-operator cloud dashboard and an offline release staging
command. Verified HTTPS browser sign-in, advancing samples, logout and
anonymous rejection against disposable PostgreSQL 16 and 18 pairs. Exercised
the 0003 guard, explicit upgrade and repeat 0004 drift check. Browser tests
used a temporary localhost certificate. Production still requires a trusted
edge, backup and restore evidence, release approval and a 24-hour observation.
No Railway deployment or new resources in this change.

## M14 · Workspace accounts

R11, [ADR 0009](docs/adr/0009-workspaces.md). Use an independent factory
and migration branch. The synthetic PostgreSQL 18 HTTPS lab verified two
owners with the same organization label, rejected cross-origin logout,
forged organization selection, duplicate registration and revoked cookies,
and checked expiry and table permissions. The existing desktop and mobile
dashboard tests passed. Keep Railway and its deployment settings unchanged.
Review the ingest identity and tenant storage design before M15. No public
registration, DB enrollment or production changes in this milestone.

## M15 · Outbound agent

R7 and R12. [ADR 0010](docs/adr/0010-agent.md) keeps observer credentials
in the agent. Verified one real synthetic PostgreSQL 18 read, successful
HTTPS delivery, concurrent duplicate rejection, scoped reads, invalid
tokens, expiry of the submission window and revocation. Keep enrollment,
rotation and user installation instructions for M16. Review credential
lifecycle, cleanup of inactive installations and abuse controls before
external access. No change to the operator deployment.

## M16 · Database enrollment

R7 and R13. [ADR 0011](docs/adr/0011-enrollment.md) keeps PostgreSQL login
details in the installation environment. Verified the mobile owner forms,
alias uniqueness, isolation across two organizations, stale submissions,
token replacement and irreversible revocation in a disposable PostgreSQL
18 lab. A real agent used a newly registered token. Deployment and M17
alerting remain separate decisions.

## M16.1–M17 · Agent reliability and alert management

R14 and R15, [ADR 0012](docs/adr/0012-alerts.md). Implement the approved
preconditions from the [M16 gap analysis](docs/M17_GAP_ANALYSIS_KO.md)
and in-app delivery on disposable PostgreSQL. Legacy installations still
accept v1 until v2 takeover. Test source failures, signal silence, delayed
metrics, replay, owner isolation, credential retirement and recovery.
A wall-clock pause exposed a false delivery warning when the last slot
preceded the heartbeat. Evaluate delivery lag at the last known contact
and reserve wall-clock silence for the signal rule.

No Railway changes. Moving beyond loopback, sending external messages,
query performance alerts, MySQL agents and Copilot integration need
separate review. Do not proceed to M18 automatically.

Verified 115 host Pytest cases with 21 Compose-only skips, 16 dashboard
browser tests, and an interactive pause with no browser requests for 80
seconds. The server opened exactly one signal incident and recorded one
recovery after the same agent restarted. No hosting acceptance is implied.

## M17.1–17.2 · Engine-aware observations

The owner approved PostgreSQL wait categories and a MySQL 8.4 agent in the
isolated workspace. Check actual agent delivery with both engines, reject
mixed streams and keep the public schema unchanged. Per-query transport
and analysis follow in a separate M18 review.

## M18.1–18.5 · Owner-approved isolated query diagnosis

Deliver typed agent projections, revision-scoped analysis, load rankings,
the evidence dashboard and labelled checks together after the M17 engine
PR. No Railway changes or public schema upgrades. See the
[validation record](docs/M18_VALIDATION.md). M19 requires separate approval.

## M19 · Remote agent
Approved for implementation and disposable synthetic testing. Follow the
[design and test gates](docs/M19_REMOTE_KO.md). Staging deployment, new costs,
domains, production changes and M20 remain unapproved.

### M19 checkpoint · paused at owner request

Local branch feature/m19-remote-agent follows PR #20. Design committed
first. Ruff and 159 host tests passed, 22 skipped. Dockerfile.agent built
as dip-agent:m19. The disposable two-site simulation passed with
`CHROMIUM_PATH=/usr/bin/chromium DIP_TENANT_TEST=1 DIP_REMOTE_TEST=1 bash lab/check-resume.sh`.
It uses one Docker host, not two independent physical networks.
Resume by tightening negative assertions and checking package install,
upgrade and rollback, adding CI and onboarding docs, reviewing least
privilege, then submitting the M19 PR. No live staging, domains, cost
or production changes without separate approval.

### M19 resumed

159 host tests passed with 22 environment-specific skips. The single-host
Docker lab passed the checkpoint e8b4911 → candidate → checkpoint queue
test across separate agent containers. Verified TLS failures, HTTP 429,
per-tenant isolation, recovery, revocation (401) and the receiver ACL.
CI recreates the current image. Independent sites and a real Railway
staging deployment remain unverified and require a separate decision.

## M20 · Local release preparation

The owner resumed the README, public release preparation and isolated
benchmarks. Build and verify only the offline walkthrough. The
[release decision](docs/RELEASE.md) holds live publication, new domains,
staging and costs for explicit approval.

## M21 · Standard workload smoke tests

Ran the disposable PostgreSQL 18 and MySQL 8.4 agents against pgbench,
Iris aggregation and Sysbench. Recorded failed attempts, prepared command
visibility and accepted deltas in [the report](docs/M21_BENCHMARKS.md).
No real data from users or companies. No hosted changes. The optional
six-incident local model check reproduced 8/12 raw evidence choices across
both orders. Keep these regression results separate from benchmark TPS.

## Offline walkthrough expansion

Added a simulated agent signal loss and recovery based on ADR 0012 and
hardcoded aggregate results from the M21 reference run. No raw inputs,
receiver client or new permissions. The Pages release is separate.
Next proposed step is the [independent network trial](docs/M19_REMOTE_KO.md).
Real sites, staging, publication and spending remain on hold.

## M22 · Original remote connectivity plan

The owner requested the original network trial without involving other
projects. Extend the disposable M19 fixture with two continuous agents,
a single-site outage, replacement, replay and aggregate evidence.
Keep real networks, deployment and expenditure behind separate approval.
See the [trial protocol](docs/M22_NETWORK_KO.md).

The first smoke run stopped before replacement when the expected three
samples were not confirmed at the check. Container creation took about five
seconds on this Docker host. Pre-create stopped containers before the
timed interval and keep one queue writer. The repeat passed with 12
complete slots per site and all five queued events present exactly once.
Final delayed receipt was 63 seconds after scheduled reconnection.

## M23.1 · Private staging rehearsal

Reuse the M19 two-engine lab and receiver through a verified HTTPS gateway.
Retain direct tests. The first integrated attempt returned 502 before the
first expected 401. A gateway-local route alone did not establish upstream
readiness. Check the actual heartbeat path with no token, then exercise
unrelated upstream trust and recovery. See the [Korean guide](docs/M23_STAGING_KO.md).
The operator deployment, other repositories and hosted infrastructure remain
unchanged. Independent sites and hosted staging are separate decisions.

### M23.2 site preparation

Split local observer, certificate and persistent queue checks from browser
and receiver setup. Use disposable synthetic targets only. The external
trial remains on hold pending an approved receiver and independent sites.

### M23.2 A–C · Optional managed store

Rehearse explicit direct and session configuration, tenant-only migration
and bounded retention locally. No hosted project, public ingress or live
trial approved. See [verification and deployment gates](docs/M23_SUPABASE_KO.md).

### M23.2 F · Private receiver preparation

Build a dedicated staging image and rehearse restore, receiver authentication,
revocation and pooled reconnect locally. Keep hosted restore, CLI submission,
costs and external ingress behind independent approvals. See the
[receiver guide](docs/M23_RECEIVER_KO.md).

### M23.2 · Synthetic live demo preparation

Rehearse edge termination, verified receiver forwarding and a bounded
public view on disposable networks. [Release gates](docs/M23_GATEWAY_KO.md)
include an independent restore, cost review, source controls and approval
for service creation and public ingress. Keep the static walkthrough intact.

## M23.2 · Gateway peer verification

ADR 0020 requires exclusive socket peers and per-source quotas. CI checks isolated peer rejection and container logs. Provider evidence remains mandatory before launch.

## M23.3 · Authenticated Cloudflare ingress

ADR 0020 leaves public launch blocked, so add a second ingress profile that
does not depend on Railway proxy addresses. A Worker signs each request and
reaches a loopback gateway through Workers VPC and a tunnel. The direct
profile, the private receiver and the database schema stay unchanged.
See [ADR 0021](docs/adr/0021-cloudflare-ingress.md) and the
[Korean guide](docs/M23_CLOUDFLARE_KO.md).

Findings while building:

- An agent treats 403 as revocation and drops its credential. The Worker
  reports every ingress fault as 502 instead.
- A bare `wrangler deploy` without a default configuration offers to publish
  the asset directory. A default configuration that cannot build blocks it.
- `wrangler dev` calls the real VPC Service. Local tests replace the binding.
- The store accepts one sample per 15-second slot, so the lab waits for an
  unused slot after a restart.

Deployment, provider checks, spending and M24 remain on hold.

## M23.4 · Always-on agent and a real workload

The owner raised the planning target to USD 15 a month and asked for a demo that
runs without a personal computer. Add an isolated target, a bounded pgbench
generator and a hosted profile of the existing agent. See
[ADR 0022](docs/adr/0022-hosted-agent-workload.md), the
[agent guide](docs/M23_HOSTED_AGENT_KO.md), the
[workload guide](docs/M23_WORKLOAD_KO.md) and the
[cost model](docs/M23_COST_MODEL.md).

Findings while building:

- Railway private networks do not cross projects, so the existing synthetic
  PostgreSQL cannot serve this demo without a public port.
- Before the marker header, a Cloudflare error page with 403 would have retired
  the agent credential.
- libpq fails when HOME is unreadable. The agent sets it after it leaves root.
- `to_regclass` raises an error for a schema the login may not use. The identity
  check reads the catalogs instead.
- The store has no scheduled retention. One agent needs at least six cleanup
  runs a day.

Deployment, provider checks, spending, hosted workloads and M24 remain on hold.

Post-merge review of #36 found that dip.hosted accepted alternate PostgreSQL
destinations. Enforce the documented demo host, port and database before
connecting. The general remote agent retains configurable targets.

## M23.5 · Public staging verification

Use the [handoff](docs/M23_LIVE_KO.md) to verify the approved staging Worker.
Local tests use simulated responses. Record the real host only after external
checks. No production change, credentials or provider configuration in Git.

### M23.5 synthetic retention review

Develop and validate seven-day retention for the new synthetic installation only. Preserve existing data and volumes. No hosted installation, deletion or scheduled execution is approved by this change.

### M23.5 retention re-review

Address the P1 privilege and enrollment findings on PR 40. Only isolated
synthetic regression tests are authorized. Hosted execution remains blocked.

### M23.5 hosted target log regression

During a fast shutdown, PostgreSQL can append a relation name to a fatal
diagnostic for a blocked update. Use terse server logs on the disposable
demo target. Force that overlap on the first target in both hosted CI jobs.
Keep the sensitive output checks and report only source and category.
The old failure message cannot identify the original match.

### M23.5 retention guard on managed PostgreSQL

The guard from PR 40 rejected every membership of the cleanup role. A role
created by a non-superuser administrator always has one ADMIN-only grant, so
installation on Supabase would fail. The lab used a superuser and missed it.
Accept that exact row only and create the lab role the same way. Hosted
installation, deletion and scheduling remain unapproved.

### M23.5 one public site

Join the live view and the walkthrough in one navigation and redesign both.
Add a query group ranking to the live feed and a simulated workspace page.
[ADR 0024](docs/adr/0024-one-public-site.md) records the changed boundary.
The owner approved the merge and both deployments on 2026-12-25. The page,
the live feed and the rejected routes were checked on the public address.

### M23.5 live logs and wide screens

Show recorded incidents, a forecast and agent contact from the live feed, and
fill wide windows. No new route, service or credential. Local tests only.
Merge and deployment need approval.

### M23.5 menu and connection preview

- [x] Group the pages by task: Monitor, My databases and Learn. Existing links keep working.
- [x] Add a five-step preview of connecting a database. It has no input fields and sends nothing.
- [ ] One-command agent installer, after the bounded trial. Local tests only.
- [ ] Public sign-up. Needs a security review, storage limits and a cost decision.

### M23.5 measured detail behind live incidents

- [x] Keep the 24 intervals of the strongest window for the newest incidents, within the Worker's view limit.
- [x] Show charts, a window comparison and the intervals below the incident log.
- [ ] Merge and deployment need approval. The gateway restart clears the live log.

### M23.5 bounded trial

The owner approved three private services, one agent volume and at most 24 hours
of pgbench on synthetic data. The live rules reported the planned surge, slower
calls and lock contention. Cost, memory and storage are measured at the end.
Always-on operation, retention and failure recovery remain open.

A review found that a restart renewed the 24-hour limit and that the live check
rejected the newer feed fields. DIP_WORKLOAD_UNTIL now sets a fixed end, and the
check follows the gateway's fields. The running trial keeps its old image.

## M23.5 follow-up

Reconcile slot coverage (#52), measure physical capacity and offline
compression (#51), rehearse scoped counter cleanup and restore with new
roles on PostgreSQL 16 and 18. Keep release packaging preview-only.
No authorization to run a workload, deploy, schedule or delete hosted data.

## M24.1–M24.4 · Local synthetic preview

The owner approved local PostgreSQL 16/18 validation, a minimal role
script, profile setup and diagnostics alongside M23.5 stabilization.
See ADR 0026. Live customer connections and signed releases remain separate.

## M24.5–M24.6 · Manual releases and recovery

Owner-approved local synthetic work. Verify signed, compatible packages,
reject replay, retain one rollback candidate, and test recovery from a
lost connection, a changed password and a disposable database restart.
See ADR 0027. No hosted updates, automatic downloads or real release keys.

[Public demo activity](docs/DEMO_LIGHT.md) · Isolated read-only validation and clock diagnostics. Hosted rollout pending.

[Continuous public demo](docs/adr/0047-continuous-demo.md) · Owner-approved fresh connection, scoped hourly cleanup and light load without a near end.
