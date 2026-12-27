# M26 · PostgreSQL database health

## Try it with synthetic data

Follow the [local workspace walkthrough](M25_WORKSPACE.md). Select
**Database health** under your alias. The local and standalone shop
launchers enable the new metrics. The [private staging rehearsal](M25_5_CLOUD.md)
still requires separate approval for deployment. No public signup is live.

After the first reading, start continuous collection. Refresh after two
15-second intervals. Use the previous and next hour links to inspect
history and expand **Sample details** for exact bytes and UTC times.
Wait for two size readings in the same uninterrupted run to see growth.
One synthetic checkout can exercise the counters. Observer connections and
other clients also contribute, so TPS does not count purchases.

Owners and active viewers can read the same installation history.
The page at `/health/{source}` and JSON at
`/api/v2/installations/{source}/health` accept an optional UTC epoch
`end` in seconds within the last seven days. Each view includes up to 240
slots ending at the inclusive aligned slot and reads one earlier baseline.
The newest slot may still be open. Unfilled slots include time before
enrollment and pending delivery. They do not measure data loss.

## Interpretation

| Reading | Scope and calculation |
|---|---|
| Connectivity | Last probe outcome. Live readings over 45 seconds old are stale. No observations means unknown. |
| Uptime | Completed seconds from PostgreSQL postmaster start to the target clock. Suppressed on implausible times or more than five seconds of clock skew. |
| Connections | Current database backends including the observer. Server max connections is a separate shared setting. No implied free capacity. |
| TPS | Database commits plus rollbacks divided by elapsed monotonic seconds using counter differences. |
| Buffer cache | 100 × change in block hits divided by the change in hits plus reads. Idle intervals have no ratio. OS cache hits are outside this measure. |
| Deadlocks and temporary files | Database counter changes across adjacent samples, in events, files and bytes. |
| Size | Current database bytes, displayed as decimal MB. One attempt at startup and at most once per 300 monotonic seconds during a run. The last measurement carries its own timestamp. |

Rates require adjacent slots, two successful polls, the same epoch,
restart, reset and scope, a valid clock and a 10–20 second elapsed time.
Treat counter regressions and missing data as breaks. A failed size
lookup is isolated with a savepoint. Suppress size change across breaks
or measurements more than 330 seconds apart. A negative change is valid.
Older agents can still supply transaction rates and uptime.

## Measured storage impact

The local PostgreSQL 18 rehearsal used the M24 agent against the restricted
shop. The managed store fixture measured one synthetic JSONB observation
with `pg_column_size` after removing optional fields for each comparison.

| Payload | Bytes |
|---|---:|
| Legacy | 580 |
| Health without size | 776 |
| Health with size | 808 |

At 40,320 slots and one size reading every 20 slots this example adds
7,967,232 bytes per database per week. Actual readings vary with counter
widths, restarts and extensions. These are JSONB value sizes. Heap pages,
indexes, WAL, TOAST, bloat, existing data and provider accounting require
independent measurement. No raw observation is duplicated. The existing
seven-day read limit does not remove rows. No cleanup is scheduled.

## Reuse and rollout gates

1. Keep the existing public gateway, bounded trial, production project
   and populated t007 store unchanged. Confirm actual workload completion,
   retention policy and the unexplained volume accounting first.
2. Reuse the M25.5 images, SQL roles, deployment workflow and verified TLS
   contract. Prefer an available empty database project and an isolated
   staging network with the existing provider accounts. Inventory available
   projects, domain ownership, billing scope and limits before provisioning.
   Never run the invitation overlay on the populated trial database.
3. Compare incremental memory, CPU, egress, disk and domain costs against
   the all-provider USD 15 ceiling. At USD 13 review capacity. If a separate
   store or route is unaffordable, continue the local lab and request a
   decision on a reviewed isolation migration. No production retirement
   or data movement is implied.
4. After approval, upgrade the private receiver and workspace together
   before enabling Agent health. Older strict readers reject new fields.
   Use reviewed manual signed updates. For the generic CLI the flag is
   `./dip-agent run DIRECTORY --health`. The default and public demo
   agents omit the extension. Disable it and drain outstanding events
   with compatible readers before rolling back. Never discard a queue.
5. Verify access removal, first samples, actual bytes per day, target
   overhead and clock behavior in the separately approved environment.
   Check seven-day capacity against the 350/400 MB store gates before
   unattended use. No live cost or capacity guarantee follows from this lab.
