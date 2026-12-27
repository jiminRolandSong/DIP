# M23.5 bounded week · early checks

The owner continued a separate synthetic run that booted on 2026-12-26
at 14:12:41 UTC. The expected seven-day endpoint is Jan 2 at 14:12:41 UTC.
The hosted deadline value is redacted. Validate actual finish separately.
The first aligned slot was 14:12:45 UTC. Through 14:23:15 the store had
43 distinct slots in 43 observations, no gaps and zero reported drops.
A healthy finish requires separate evidence for the final interval and
shutdown. Workload completion does not stop the agent.

Review Agent volume at 700 MB and escalate for a stop decision at 800 MB
of about 1,002 MB. Use 350/400 MB for database usage, USD 13/15 for total
monthly forecast and 60/300 seconds for gaps. Flag any dropped samples.
The owner approved read-only checks, no automatic intervention.

## Physical storage rehearsal

Run bash lab/check-physical.sh from a locked development environment.
One network-isolated PostgreSQL 16 instance loads 5,760 synthetic JSONB
observations with 30 groups into each temporary table. Both use the same
event IDs, three indexes and fixed receipt timestamps. Total relation
size includes indexes and TOAST. Random identifiers may affect results.

| Changing groups | Full bytes | Sparse bytes | Reduction |
|---|---:|---:|---:|
| 6 of 30 | 14,598,144 | 11,034,624 | 24.4% |
| 30 of 30 | 13,754,368 | 13,754,368 | 0% |

This excludes counters, shared objects, WAL, churn and restore costs.
The experiment falls short of the roughly 39% physical saving needed
for five equivalent streams. Keep the current store and checkpoint policy.

## Agent write accounting

Run python -m lab.agent_io_trial on Linux. Each isolated trial accelerates
240 synthetic observations. Process write_bytes is cumulative kernel
accounting. The file sizes are allocations remaining after the run.

| Mode | Write bytes | SQLite allocated | Health allocated |
|---|---:|---:|---:|
| Health only | 983,040 | 20,480 | 4,096 |
| Queue, immediate success | 15,728,640 | 20,480 | 0 |
| Combined, immediate success | 16,711,680 | 20,480 | 4,096 |
| Combined, simulated 503 | 15,798,272 | 1,019,904 | 4,096 |

The outage retained 240 samples. Retry timing and filesystem behavior
vary. This does not reproduce hosted volume growth. Keep SQLite durability.
Compare two synchronized provider and agent_disk snapshots on the actual
mount when shell access is available. Check deleted open files and skipped
directories separately. Never clear a queue to diagnose storage.

## Read-only attribution

Use the standalone [probe](../../dip/disk.py) with Python via stdin on
an authorized running container, or python -m dip.hosted --disk on a
future image containing this change. No volume writes are needed.
Repeat after 30–60 minutes and compare UTC-aligned allocated bytes,
filesystem used bytes and Railway volume usage on the same mount.
Neither cumulative writes nor a single snapshot proves a leak. If the
file totals stay flat, inspect skipped entries and unlinked open files
with a separately authorized operator before attributing provider growth.

## Operator measurements and interim results

On Dec 26 UTC the operator measured the same Agent mount at 14:34:26
and 15:04:44. Both snapshots showed 294,912 bytes of filesystem usage
and 950,382,592 available. Files allocated 28,672 bytes total, including
20,480 for SQLite and 4,096 each for health and binding. Neither snapshot
showed journal, WAL, SHM or other files. The store recorded all 121
expected slots in one Agent epoch between snapshots.

Railway one-minute maxima for the same volume instance were 129,810,432
and 128,212,992 bytes in the corresponding minutes. The metric peaked at
131,571,712 at 14:53 and fell to 127,369,216 at 14:56. The zero change
inside the mount and the provider metric differ. These snapshots do not
capture transient files or identify the provider accounting mechanism.
Continue tracking both measurements. Do not extrapolate a fixed leak rate.

The Dec 27 01:35 UTC cutoff covers 2,729 aligned slots from Dec 26
14:12:45 inclusive through Dec 27 01:34:45 inclusive. One observation
per slot, 2,729 distinct events, zero off-grid rows and zero reported
drops. Receipt minus agent observation p95 was 3.245 seconds, maximum
4.564 seconds. Database size was 40.56 MB and Railway Agent usage in the
last minute was 167.38 MB. This is interim evidence. The actual stop
time, final costs and seven-day coverage still need verification.
