# M23.5 bounded trial follow-up

## Owner-reported staging results

The workload stopped. The operator reported 5,794 stored samples, no known
loss, typical delivery in 2.2 s, a maximum of 14.6 s and an all-project
projection of USD 9–12 per month against the USD 15 budget. These are reported
observations pending independent reconciliation. Exactly 24 hours at 15 s
has 5,760 slots in a half-open interval. Compare distinct slots per installation
against the actual UTC window, separating warm-up, late arrivals, duplicates
and gaps before claiming complete coverage.

## Alert quality

Roughly a quarter of reviewed incidents were reported as returns from idle.
The local regression varies leading idle time from 15 to 285 seconds in a
five-minute baseline, then resumes at 30 calls per interval with stable mean
latency. Version 1 flagged 10 of 19 cases. Version 2 flags zero. This measures
one synthetic pattern. It does not estimate the remaining field error rate.

Keep the full five-minute comparison in evidence. For volume only, also
require a doubling against the rate since the first interval with calls,
including any later pauses. With less than a minute of that history a real
surge may be delayed. Slowdown and lock rules still run. Compare labeled
normal returns and genuine surges separately in the next approved rehearsal.

## Agent storage

Reported disk use grew from 13 to 112 MB. In a temporary local Spool with
the two-group fixture from tests/test_performance.py, each put was followed
by a simulated 201 drain. At 1, 1,000 and 5,794 cycles the queue file used
20,480 bytes and the queue was empty. This excludes network stalls, retries,
container layers and provider accounting. The 2,048-page SQLite limit at
4,096 bytes per page covers 8 MiB of main database pages only.

For an authorized, already running Linux agent, take two metadata snapshots
and compare their deltas with the same period and mount in provider metrics.
For example, on an isolated Docker host with AGENT_CONTAINER set, run

```sh
docker exec -i "$AGENT_CONTAINER" python - < lab/agent_disk.py
```

This only reads filesystem metadata. Filesystem usage can include unrelated
allocations. Directories and links are skipped. Check the queue, journal and
other allocated bytes separately. If file growth cannot explain the increase,
check volume versus container metrics and deleted open files before attributing
the growth to SQLite. Do not restart a stopped agent, open payloads, vacuum,
delete files or start another workload for this check.

## Capacity decision

Treat three databases at seven days under 500 MB as a provisional estimate.
Before adding agents, measure daily bytes per agent including indexes, shared
overhead and cleanup headroom. Compare sparse query storage against the full
stream in isolation for ranking, counter continuity and missed incidents.
Keep collection unchanged pending evidence. Any retention installation and
scheduling require separate approval and [ADR 0023](../adr/0023-demo-retention.md).
