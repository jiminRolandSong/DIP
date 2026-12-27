# Telemetry data model

M2 migrates target, sample, database_point, query_group and group_point. M3 adds assessments, findings and evidence in revision 0004. Use a separate PostgreSQL instance. Store timestamps as timestamptz, counters as bigint or double precision matching the source, durations in milliseconds. Use explicit typed columns for hot metrics. JSONB is reserved for bounded capability details, quality reasons and versioned evidence.

```mermaid
erDiagram
  TARGET ||--o{ SAMPLE : owns
  SAMPLE ||--o| DATABASE_POINT : measures
  SAMPLE ||--o{ GROUP_POINT : observes
  QUERY_GROUP ||--o{ GROUP_POINT : identifies
  SAMPLE ||--o{ ASSESSMENT : ends
  ASSESSMENT ||--o{ FINDING : yields
  FINDING ||--|{ EVIDENCE : cites
  SAMPLE ||--o{ EVIDENCE : supports
```

| Relation | Keys and payload |
|---|---|
| target | UUID PK, safe alias, engine, source generation, capabilities. Connection configuration lives outside storage. |
| sample | UUID PK, unique (target_id, slot_utc), captured_at, process epoch, monotonic tick, elapsed_ms, restart and reset markers, eviction count, family status, analysis state |
| database_point | sample_id PK/FK, commits, rollbacks, database reset time, active_count, lock_wait_count |
| query_group | UUID PK, unique (target_id, generation, engine_key). PostgreSQL key includes database OID, role OID, queryid and toplevel. No query text. |
| group_point | PK (sample_id, group_id), cumulative calls, total_exec_ms, sampled lock wait count. Missing family fields nullable with reason. |
| assessment | Unique (end_sample_id, rule_version), ID PK, window bounds, status and per-group exclusions |
| finding | ID PK, unique (assessment_id, group_id, rule_code), measured values, thresholds, caveats and next check |
| evidence | PK (finding_id, sample_id, metric), window role and optional group reference |

Index sample by target and capture time, group_point by group and sample, and assessment by evaluation end time. Use FK constraints throughout. Rotate generation on source replacement or incompatible upgrade. Query IDs may collide or change across versions. Never equate IDs across targets. Require operator re-registration on replacement.

## Computation and retention

- Preserve original cumulative observations. Derive interval values at read or analysis time. For adjacent valid observations A and B, calls = B.calls − A.calls and execution_ms = B.total_exec_ms − A.total_exec_ms. Divide by measured elapsed seconds for rates. Window mean = sum of execution deltas / sum of call deltas. Zero calls gives an undefined mean. Gauges remain point observations.
- Invalidate the affected interval on first sighting, missing predecessor, skipped slot, process or server restart, reset marker change, decreasing counter, or changed scope. Reject statement comparisons on eviction changes or unstable markers. A selective reset followed by rapid regrowth may escape detection. Never substitute zero. Use the next stable pair to resume.
- Write a sample and its points together. A pending analysis flag allows replay after a crash. Commit assessment, findings, evidence and completion flag together. Replays use unique keys. Failed polls can store status-only rows.
- At 15 s, seven days gives 40,320 slots and up to 4,032,000 group points at 100 groups per slot. Measure actual table and index sizes in M4. Limit group rows to the tracked set, with unattributed waits retained in database totals.
- Hourly, expire assessments whose earliest required observation is older than seven days, then prune unreferenced old samples and dependent points in batches of 1,000. Remove orphan groups. Keep findings only while all inputs exist. Report cleanup lag. No rollups until read latency or disk measurements justify them.

## M15 installation counters

The independent tenancy revision t002 adds installation UUID, owning
organization, unique token digest, optional revocation time and last
accepted slot. Counter rows use (installation_id, slot) as primary key.
Slot is Unix time in seconds rounded down to a 15-second boundary.
Commits and rollbacks are cumulative database totals. Do not infer rates
or continuity across resets. Writes prune up to 1,000 rows older than
seven days per reporting installation. Latest reads exclude older data
and revoked installations, with at most 100 installations per response.
Inactive rows persist until the disposable lab is removed. The public
telemetry schema remains at 0004.

## M16 tenancy t003

Backfill legacy labels from the installation UUID. Active aliases are
case-insensitively unique per organization. Cap new registrations at 100
active installations. Rotation replaces the digest and revision and saves
the previous slot without resetting replay protection. Inventory includes
pending installations. Latest reads exclude pre-rotation and expired
samples. Revocation hides the installation and preserves existing rows
until lab teardown. Public telemetry revision 0004 remains unchanged.

## Tenancy t004

The installation row remains the authoritative organization mapping.
A stream is the current credential generation. Observation keys are
(installation, event UUID) and (installation, 15-second slot). Retry of an
identical accepted event returns 200, conflicting reuse 409. New events
return 201. A missing initial heartbeat returns 428. Accept up to one hour
of backfill and five seconds of future skew. Only timely successful points
can advance fresh status. Each evaluation prunes up to 1,000 rows per
sample table older than seven days, including inactive installations.
Closed incidents and policy changes expire after 30 days. Notice deletion
cascades from incidents. Inventory and inbox hide retired generations.

GET /api/v2/installations/{id}/metrics accepts Unix start inclusive and end
exclusive, up to 24 hours, one hour by default. Follow the opaque cursor
alone. Pages include up to 500 rows. Rates require consecutive slots,
comparable scope, epoch, reset, restart, plausible monotonic elapsed time
and consistent target clocks. Gaps, failures and counter decreases yield
a null rate with a reason. GET /api/v2/alerts returns current streams,
up to 400 current-generation incidents and the latest 100 delivered notices.

## Tenancy t005 and M18

Installation.engine binds accepted events across rotations. Optional
queries in observation.payload carry status, reset_us (Unix microseconds),
evictions, truncated and up to 100 unique groups with opaque UUID,
cumulative calls, cumulative execution_us and nullable sampled locks.
No new migration for M18. Existing events without queries remain readable
and cannot support statement findings. Reports are recomputed on demand
and share the seven-day retention and revision filter.

GET /api/v2/installations/{id}/performance uses an optional inclusive Unix
end rounded down to 15 seconds, defaulting to the latest sample within
45 seconds. Topics are investigate, latency, volume and locks. Evidence
includes event IDs and UTC slots. An explicit end requests historical
analysis even for a disconnected agent.

## Tenancy t006

ingress_budget stores one row per organization and event class. The
remote_push wrapper charges valid credentials up to 600 heartbeats and
1,200 samples per UTC minute, including retries. Invalid credentials
return 401. Excess requests return 429 and retain queued samples.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

Tenant t007 adds tenancy.prune(integer) for 3–7 days of raw retention by observation.received and counter_sample.slot. Each call deletes at most 1,000 expired rows per table. Operator revision 0004 is unchanged.

## M26 · Database health

The optional v2 health object contains connections, max_connections, hits, reads, deadlocks, temp_files and temp_bytes. Sparse size_bytes and size_error are mutually exclusive. See [M26](M26_HEALTH.md) for units and timing.

## M27 · Session evidence

An optional v2 sessions value carries a closed failure status or client counts, ages and at most 16 directed links. Read [M27](M27_SESSIONS.md) before interpreting ordinals, milliseconds and sample counts.
