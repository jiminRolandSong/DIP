# M23.5 verification · 2026-12-26 UTC

Source reviewed at 0c53001. Synthetic staging only. No changes to providers.

## Coverage

Railway shows the trial workload VM boot at 11:28:21 on Dec 25 and
shutdown at 11:28:25 on Dec 26. These are infrastructure timestamps.
The protected start receipt and exact process deadline remain unverified.
Do not restart to recover evidence.

[Coverage SQL](../../lab/m235_coverage.sql) on staging uses the next grid
boundary at each end, [11:28:30, 11:28:30 next day). One stream revision,
one epoch, 5,760 rows, 5,760 distinct events and slots, maximum step 15 s,
zero off-grid or unavailable samples. First and last slots match both edges.
All 5,760 have receipt minus integer agent observation times. Median 2.182 s,
p95 3.414 s, p99 3.671 s, maximum 14.586 s. This includes clock skew and
second rounding. It does not measure transport alone.

The reported 5,794 has no preserved cutoff here. The store begins at
11:27:30 (four earlier slots) and continued to grow past workload shutdown.
Thirty additional later slots would reconcile the count, but the original
query is unknown. Stored continuity does not exclude retries or prove
continuous load, queue drop counts or recovery from an actual outage.

## Disk

Railway volume usage for the agent mounted at /var/lib/dip rose from
roughly 14 MB to 126 MB over Dec 25 11:00 to Dec 26 13:45.
Hourly values near 117 MB around shutdown rose to 122 then 126 MB.
This isolates the provider metric to the volume and shows growth even
without the workload. The agent continued collecting. The main SQLite
file limit alone cannot explain the delta.

Both queue commits with rollback journals and atomic health replacements
produce recurring writes. Investigate filesystem block accounting and
reclamation before changing durability. Compare two agent_disk snapshots
on the same mount with provider samples, include skipped directories and
deleted open files in a separate operator review if totals diverge.
No live container shell was available through the connector. Do not
attribute the increase to one file or assume it scales linearly.

## Operations

Railway workspace projection USD 6.24 for Dec 20 to Jan 20, USD 2.42
usage so far, USD 5 minimum, before tax. The forecast includes other
projects and reflects current activity. Project cost breakdown unavailable.
Keep the owner's USD 9–12 all-service estimate provisional against USD 15.
Recheck Worker usage, egress and plan limits before enabling continuous use.

Keep original production isolated. Latest successful DIP deployment matches
M3 d4894d6. DIP lists the repository without a branch. The separate
dip-setup configuration still names main and runs alembic current with
restart disabled. Verify both deployment triggers before merging.
Service status alone cannot establish freshness, schema or backup health.
Upgrade only after checking consumers, storage ownership and a tested
restore on a copy. Retire only after confirming no dependencies and
obtaining explicit approval. No bootstrap or production changes.

## Delivery cross-check

The workload emitted one finished event at shutdown. Within the aligned
window the agent emitted 29 delivery errors (five 502, twenty-four 503).
The agent also maps transport exceptions to 503. Logs do not distinguish
heartbeats from samples. These are failed attempts, not missing slots.
At 13:58 UTC on Dec 26 the stream heartbeat matched the epoch of all
5,760 samples. It reported available, zero queued, zero dropped and no
storage error. This corroborates recovery without establishing peak backlog.

The t007 store also had 5,760 counter rows in the window. No demo_scope
or prune_demo was installed. Keep existing data intact and do not enroll
the existing stream retroactively. The original production volume readings
were approximately 274 MB for telemetry and 164 MB for target.
