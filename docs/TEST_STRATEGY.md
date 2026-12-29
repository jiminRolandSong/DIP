# Test strategy

[M29.12](M29_12_BETA.md) · Rehearse the owner and viewer paths, private download gate, listener hints and budget holds.

[Desktop acceptance](M29_11_DESKTOP.md#engineering-and-acceptance) covers native runtime packaging, protected profiles, loopback probes and foreground shutdown.

[M29.10 tests](M29_10_PRIVATE_CLOUD.md#validation) separate installer packaging, Windows acceptance, synthetic multi-tenant TLS rehearsal and hosted acceptance.

[M29.9](M29_9_ONBOARDING.md#validation) checks local discovery, owner-only delivery evidence, pause and rotation on synthetic profiles.

## Fast feedback

Use Pytest for deterministic tests with a fake clock and typed synthetic snapshots. Run these on every change after implementation begins.

| Layer | Checks |
|---|---|
| Adapter contract | Full, aggregate-only, denied and timed-out sources. Verify resource closure, scope and absence of sensitive fields. |
| Arithmetic | From 100 calls and 800 ms to 130 calls and 1,400 ms in 15 s expect 2 calls/s and 20 ms/call. Combine with 10 calls at 4 ms to get 16 ms/call. Test zero calls, resets, eviction, gaps, skew and group reappearance. |
| Rules | Boundary values for every threshold, mixed volume and latency, unrelated waits, insufficient calls and truncated coverage. Replay identical input with fixed rule version. |
| Repository | Migrate empty database, reject duplicate slots, race two writers, interrupt before and after each commit, replay and expire evidence. |
| HTTP and UI | Validate OpenAPI, time bounds, stable pagination, safe errors and detail links. Browser test selection, keyboard navigation and missing-data states. |

Run integration tests against disposable PostgreSQL 16 and 18 instances with and without statement tracking. Force separate target and repository outages. Confirm recovery, stale indicators, failed write probes and [security canaries](SECURITY.md). CI runs fast and integration checks on pull requests, adding frontend type checks, build and browser smoke tests at M5. Run timing-sensitive experiments locally.

## Lab protocol

Pin image digests and record commit, host resources, seed, data size, role profile, settings, cadence, thresholds and UTC event times in a credential-free manifest. Start each scenario from the same synthetic 100,000-order dataset, seed 42. Warm up for one minute, take an initial snapshot, then measure five complete baseline minutes, one intervention minute and two recovery minutes. Align intervention to an evaluation boundary. Run each scenario three times.

- **Control** — One paced client issues the same parameterized row update twice per second. Expect no volume or contention label.
- **Volume** — Raise the same client to six calls/s without a holder. Expect volume if mean is stable. Record achieved rate and actual mean. An unstable run needs investigation before acceptance.
- **Contention** — After five seconds hold the hot row in another transaction for 35 seconds, then roll back. Allow the blocked update to finish before the minute ends. Use a 45 s workload statement timeout and a 50 s holder safety timeout. Expect a slowdown with at least two attributed wait observations and a contention hypothesis. Verify no remaining holder and resumed baseline throughput.
- **Missing evidence** — Replay the contention run with wait identity removed, then with a missing statement sample. Expect no attributed contention in either case and explicit insufficient coverage in the second.

Require expected outcomes in all three valid repetitions. Preserve failed manifests and diagnose variation. Use a fresh baseline before another intervention because the moving comparison window includes the previous incident.

## Budget measurements

On a documented reference host, run five paired 10-minute unpaced four-client trials against the same dataset, alternating collector off/on order. Keep statement tracking enabled in both. Compute median paired throughput loss as 100 × (1 − on/off) per pair, then take the median. Measure p95 poll wall time across enabled runs and report errors separately. Record target and repository resource use.

Populate seven days of synthetic history at the tracked-group cap. Measure table and index sizes, pruning time and p95 per endpoint over 100 warm one-hour requests each for metrics, query ranking and findings with default pagination. Report cold reads separately. Compare with [requirements](REQUIREMENTS.md). No benchmark has run in Phase 0.

## M2 acceptance run

Start a fresh Compose lab with the restricted observer. Wait for a healthy sample and record its UTC slot S. Leave the same API worker running through S + 600 seconds. Request /api/v1/metrics with from=S minus 15 seconds, to=S plus 585 seconds and limit=50. Verify exactly 40 available slots, all unique with a 15-second separation, and no fabricated activity or wait counts. Confirm one epoch and 40 matching database points in telemetry. The elapsed_ms field measures probe and capture time before persistence. Measure total poll overhead separately in M4.

Run bash lab/check.sh on a separate randomly named Compose project. It exercises failed writes, retention with shared group references, lock exclusion, transaction rollback, capability changes, target failure records, storage gaps, pagination and restart boundaries. The ten-minute observation stays outside shared CI.

## M5 checks

Run the README frontend checks for strict generated-schema type checking
and Chromium tests covering keyboard drill-down, fixed-window selection,
pagination, missing observations, 503 freshness, mobile restricted access
and suppression of response canaries. The Compose matrix also verifies
actual asset delivery. For a non-mocked investigation use the README
lock scenario. Confirm all four timeline intervals, two attributed waits,
the rule version, original windows and 25 evidence records. Measure API
latency separately with the M4 history job. Record limitations in PLANS.md.

## M7 operations acceptance

Test disabled and cloud routes, the stale boundary, initial missing values,
commit rollback, status-only observations, leak canaries and cardinality.
Use lab/monitoring.sh on disposable PG18. Require an initial healthy scrape,
a firing alert with the target stopped but API up, recovery after a usable
commit, a firing alert with the API stopped and recovery after restart.
Check all six dashboard queries through the viewer. Repeat the M4 paired
and history benchmarks outside CI to compare application budgets.

## M15 agent

Run the [workspace lab](RUNBOOK.md#m14-workspace-lab). After the
browser checks, the fixture launches a real agent with an allowlisted
environment. Verify owner isolation, concurrent duplicate delivery,
expired and future timestamps, order, revocation and base-table denial.
Unit tests cover strict projection, browser credential rejection, size
limits, malformed counters and recovery after delivery failure.

## M16 enrollment

The HTTPS lab uses Playwright at 375px to register, rotate and revoke,
checks that the token disappears from subsequent pages and tests isolation.
The agent fixture registers identical aliases in two organizations using
the form endpoint. It tests duplicate aliases, cross-owner edits, stale
revisions, credential invalidation and replay state across rotation.

## M16.1 through M17

Run the existing workspace lab with DIP_TENANT_TEST=1 or include the
operator regression with DIP_PORTAL_TEST=1. The fixture uses synthetic
PostgreSQL, a client with only observer access and TLS. It shifts timestamps
only in disposable telemetry, uses independent owner sessions, rejects
foreign policy and history requests, checks replay and late backfill,
simulates heartbeat silence, observation errors and delivery lag, and
runs concurrent evaluators. Verify acknowledgement, recovery, mute,
disable and token retirement. For a wall-clock test follow README M17
with the browser closed between checks. Unit tests cover bounded storage,
lost acknowledgements, rotation, rate abstention and cursor isolation.

## Standard workloads

Use the [M21 lab](M21_BENCHMARKS.md) for bounded collection checks.
Validate tool errors and counter deltas before retaining aggregate output.
The end-to-end benchmark is opt-in. CI covers report rejection and
the synthetic receiver path without downloading public observations.

## M22 network trial

Run [the two-site rehearsal](M22_NETWORK_KO.md) with DIP_TRIAL=smoke
or full. The real-clock lab is opt-in. CI checks the verifier with
missing, misrouted, late, discarded and duplicate observations. A successful
Docker trial cannot attest to isolation between independent physical sites.

## M23.1 · Gateway checks

Run `bash lab/check-staging.sh` with the [lab prerequisites](M23_STAGING_KO.md).
Exercise verified TLS on both hops, wrong upstream trust and recovery,
Host and route filtering, browser context rejection, body ceilings and
the existing two-engine remote tests. Run direct ingestion separately.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

Run bash lab/check-managed.sh with PG_MAJOR=16 and 18 to check tenant upgrades, app-role denials, public schema preservation, unsafe grants and bounded retention.

## M23.2 F · [Private receiver](M23_RECEIVER_KO.md)

Exercise the image on an internal Docker network with a synthetic TLS store. Verify restore ACLs, disconnected sessions, token revocation and failed-auth limits.

## M23.2 · [Synthetic live gateway](M23_GATEWAY_KO.md)

Rehearse edge TLS through PostgreSQL on three local networks and check duplicate suppression, restricted measurements and stale views at two screen widths.

## M23.2 · Gateway peer verification

ADR 0020 requires exclusive socket peers and per-source quotas. CI checks isolated peer rejection and container logs. Provider evidence remains mandatory before launch.

## M23.3 · [Cloudflare ingress](M23_CLOUDFLARE_KO.md)

- `uv run pytest -q lab/test_ingress.py` covers signatures, freshness,
  replay, spoofed identity, quotas, rotation, configuration, receiver
  certificates and process lifecycle.
- `npm test --prefix worker` runs the built Worker in workerd, first against a
  scripted gateway and then against the Python gateway. Both languages replay
  worker/test/vectors.json.
- `npm run test:live --prefix worker` checks the page through the Worker at
  360 and 1280 px. It needs `npm ci --prefix web` and Chromium.
- DIP_INGRESS_TEST=1 extends lab/check-managed.sh from the Worker to
  PostgreSQL. A stand-in replaces cloudflared, and the real binary is checked
  only for flags, failure handling and log output.

No test reaches Cloudflare or Railway. Workers VPC, the tunnel transport,
Cloudflare rate limit accuracy and provider logs are unverified.

## M23.4 · [Hosted agent and workload](M23_HOSTED_AGENT_KO.md)

- `uv run pytest -q tests/test_hosted.py tests/test_schedule.py workload lab/test_hosted_release.py`
  covers configuration refusal, privilege drop, foreign error pages, limits,
  identity checks, the kill switch, image contents and grant locations.
- DIP_HOSTED_TEST=1 extends the ingress lab with a real target, pgbench and the
  agent. It checks login separation, TLS and identity refusal, lock waits and
  recovery, the kill switch, a database restart, an outage with an agent crash,
  duplicate-free delivery, statistics revocation, token revocation and output
  without secrets. TARGET_TAG=pg16 runs the same lab on a
  PostgreSQL 16 target built with `PG_MAJOR=16 bash lab/build-receiver.sh target`.
- DIP_HOSTED_TRIAL=1 adds one full default schedule with resource measurements.
  It takes about an hour and does not run in CI.
- `node web/check-live.cjs` checks the page at 360 and 1280 px.

All services share one Docker host. Railway volumes, private DNS, real memory
billing and Cloudflare limits are unverified.

Use DIP_RETENTION_TEST=1 with bash lab/check-managed.sh for PG_MAJOR 16
and 18. Only the disposable bootstrap harness may run the retention scripts.
Check independent ACL and membership failures, rollback, overlapping jobs,
scope, exact cutoff, rotation, revocation, batches and restored privileges.

## M24 local preview

Run lab/check-preflight.sh with PG_MAJOR 16 and 18 in the isolated Linux
lab. Use the host suite in lab/trial for setup, queue and privacy checks.
The local TLS fixture checks the expected bearer and typed v2 payloads
without contacting a deployed receiver. Keep hosted verification separate.

## M24.5–M24.6

[Manual release tests](M24_UPDATES.md) cover invalid signatures, incompatible
formats, failed import, locked installations, failed atomic replacement,
post-activation corruption, replay after rollback and retained data.
Keep real signing keys and provider access out of these tests.

Run `uv run python -m lab.check_personal` with local Docker and the [M25 prerequisites](M25_WORKSPACE.md). The test uses a temporary home, checks invitation races, expiry, cancellation, cross-workspace reads, viewer mutation denial, disablement and first delivery, then removes only its two test containers and attached anonymous volumes.

## M25.5 · Private workspace

Run [the local TLS rehearsal](M25_5_CLOUD.md) for alias registration, real agent delivery, viewer isolation, revocation, quota use and rejection of unsafe runtime grants.

## M26 · Database health

Run `uv run pytest -q tests/test_database_health.py tests/test_gateway.py`, `uv run python -m lab.check_personal` and `bash lab/check-managed.sh workspace`. Check PostgreSQL 16 and 18 with the existing Compose matrix. See [M26](M26_HEALTH.md) for measurement scope.

## M27 · Session evidence

Use the [M27 checks](M27_SESSIONS.md) for real advisory lock contention, restricted and full visibility, wire limits, access isolation, timing and storage measurements.

## M28 · Incident replay

Run the [M28 checks](M28_REPLAY.md) for window bounds, resets, missing rates, restricted visibility, notification deduplication, organization isolation, revocation and TLS replay of a sampled blocker.

## M29 · Weekly reports and evidence review

Run the [M29 checks](M29_BRIEFING.md) for one-time consent, role and prompt changes, mocked provider faults, full synthetic retention, browser navigation and responsive charts.

## M29.5 · Public feature tour

Exercise the [feature tour](M29_5_SHOWCASE.md) on mobile and desktop. Verify range changes, visibility restrictions, filters, keyboard replay, simulated consent, no unexpected requests and the unchanged polling budget.
