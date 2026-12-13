# M4 laboratory results · 2026-12-13 UTC

See the [manifest](m4-manifest.json) for image digests, revisions, thresholds,
UTC boundaries, repetitions and failed attempts. [Run instructions](../README.md#m4-disposable-experiments)
and [acceptance protocol](TEST_STRATEGY.md#lab-protocol).

## R2 collection cost

Codex Cloud Linux, AMD EPYC 9V74, four cores of CPU quota and 32 GiB memory
limit, rootless Docker with vfs, PostgreSQL 18.7. Each of five simultaneous
private projects reloaded 100,000 synthetic orders (seed 42) for each phase.
Four unpaced clients updated distinct rows for 600 seconds per phase, with
statement tracking active throughout. Each update hashes a repeated 32-byte
digest (512 KiB) and increments a counter. Odd trials started with collection
off, even trials with collection on. A temporary statistics grant allowed
database-wide visibility inside the disposable lab.

| Pair | Off TPS | On TPS | Loss % | Poll p95 ms |
|---|---:|---:|---:|---:|
| 1 | 596.83 | 586.14 | 1.791 | 402.702 |
| 2 | 587.11 | 593.42 | -1.075 | 363.224 |
| 3 | 590.23 | 584.18 | 1.025 | 362.581 |
| 4 | 578.98 | 596.83 | -3.083 | 403.730 |
| 5 | 594.42 | 572.43 | 3.698 | 459.465 |

Median of 100 × (1 − on/off) was **1.025%** (goal below 5%).
All 200 enabled slots completed at 15-second cadence with zero errors.
Nearest-rank pooled p95 including persistence and analysis was **409.210 ms**
(goal below 3,000 ms). The pairs competed for the same host quota. Negative
losses illustrate scheduling noise. Repeat on dedicated hardware before
capacity planning.

Docker exposed parent cgroup totals, so we sampled process CPU ticks including
reaped children and proportional set size in each PostgreSQL container.
Enabled target means ranged from 0.579 to 0.595 cores, with sampled peak
74.30 MiB. Store means were 0.0029–0.0031 cores, with sampled peak 48.94 MiB.
These estimates exclude host page cache outside process mappings. A process
exit interrupted the first sampler. We resumed with incomplete reads excluded
and used the first and last available points per phase. Initial module mount
and seed permission failures happened before timing. Correcting bind mount
access and the container UID allowed all five pairs to run.

## R2 history and local reads

40,320 slots × 100 tracked groups produced 4,032,000 group points.
Public tables occupied 358,932,480 bytes and indexes 605,069,312 bytes.
These sizes exclude WAL, backup copies and future bloat. Pruning one hour
(240 samples) through the collector maintenance function took 232.413 ms.

| One-hour route | First request ms | Warm p95 ms |
|---|---:|---:|
| metrics | 150.617 | 102.491 |
| queries | 123.870 | 203.290 |
| findings | 11.951 | 5.307 |

Each production router served 101 local loopback HTTP requests through
Uvicorn using runtime permissions, default pagination and no concurrent
collector. Every response returned 200 and 50 items. The first read measured
a fresh route without flushing OS or database caches. Each remaining set of
100 reads met the 500 ms p95 goal. Assessments were no-match records, so
the fixture excludes variable incident and evidence payload costs.

## Sampling limits

In separate offset tests, holds starting at +5 and +12 seconds produced
respectively 0 and 1 visible waits for a 5-second hold, 1 and 1 for a
15-second hold, and 2 and 3 for a 35-second hold. Only the last two cases
met the two-sample evidence threshold. These are timing examples rather
than detection probabilities. Absence of the label cannot exclude blocking.

After adding 150 statement shapes, a new 20 ms statement ranked 154th by
cumulative time in workload statistics on the first call and eighth on the
second. The top-100 cutoff can miss a new group. Entering the ranking also
does not supply its missing baseline. Keep the cadence and surface these
limits. Compare rotating coverage against the overhead budget before
changing selection.

## R5 trial validity

The first parallel batch used the CPU-only update. Startup and teardown
overlapped other cases. Some client minutes missed up to four calls, and
volume trial 1 fell from 2.329 to 1.234 ms per call despite 360 completions.
The stable-mean check correctly withheld volume. Editing the live shell
script during this batch also interrupted finalization in three trials
(exit 127). We excluded the entire initial paced batch including the
completed control. The manifest retains these attempts.

For the replacement batch we aligned all starts, removed redundant Docker
stats sampling during paced cases and added a fixed 12 ms service delay
inside every paced update across all three conditions. This models a
stable-cost operation. The result is conditional on that fixture. Neither
the unpaced benchmark nor the production rules or thresholds changed.
Each repetition used fresh data, one minute of warmup, five baseline minutes,
one intervention minute and two recovery minutes.

## Accepted paced repetitions at fee5a7e

| Scenario | Baseline mean ms, trials 1–3 | Intervention mean ms, trials 1–3 | Calls per intervention minute | Outcome |
|---|---|---|---:|---|
| Control | 15.755, 15.288, 16.001 | 13.842, 13.774, 14.268 | 120 | No match in 3/3 |
| Volume | 16.575, 15.605, 16.087 | 13.693, 13.653, 13.686 | 360 | Volume in 3/3 |
| Lock | 16.661, 15.774, 15.176 | 695.485, 695.191, 695.181 | 51 | Slowdown and possible lock contention in 3/3 |

Each lock started five seconds into the minute and rolled back after
35 seconds. Each yielded two attributed observations. Every recovery
minute reached 120 calls and no holder remained. Replaying the same
inputs reproduced committed results with 25 evidence links per finding.
Removing wait attribution preserved only slowdown. Removing statement
coverage yielded insufficient evidence and no findings in all three cases.

The destination smoke test rejected an incorrect cluster marker, host
override and disabled lab flag before seeding. CI also tests elevated and
mismatched identities. The accepted runs meet the M4 lab gates. Recheck
timing on other hosts, especially the 20% stable-mean boundary.
