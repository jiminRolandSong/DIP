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
