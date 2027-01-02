# 0049 · Incident rules under a steady clock offset

Accepted by the owner on 2027-01-03 for the synthetic public demo only.
Changes [ADR 0043](0043-demo-clock.md) and the light load in
[ADR 0047](0047-continuous-demo.md).

## Problem

The demo database clock gains about 0.9 s a day against the Agent. After about
five days the difference passes five seconds and incident analysis stops. The
light load also causes no incidents, so the main feature has nothing to show.

## Why a steady offset is harmless here

The rules divide counters by the Agent's monotonic clock. Counters and waits
come from one sample, and the window follows the Agent's own slots. The database
wall clock is only a plausibility check. A constant offset changes no result.
A clock that jumps or runs at another speed is a different case and stays rejected.

## Decision

In the gateway's view of one installation, subtract the median offset from a copy
of the 25-sample window before the unchanged rules run. Do this only when

- an offset in the window passes five seconds
- all offsets lie within two seconds of each other. Both stamps are whole
  seconds, so a constant offset can already vary by that much
- each step of the Agent's wall clock matches its monotonic clock within 2 s
- no offset passes 300 seconds.

Otherwise the window is left alone and the shared five-second guard rejects it.
Stored samples, private workspaces, health and the shared rules keep the strict
guard. Resets, restarts, gaps and truncated statistics are still rejected.

The page shows findings again once a window is full. Before that it says that
incident analysis needs six steady minutes of samples.

## Planned incidents

Use the existing pgbench phases instead of light mode, with `schedule.DEMO`:

    baseline:13,surge:2,recovery:13,latency:2,recovery:13,contention:2

One 45-minute cycle shows more calls, slower statements and lock waits once each.
There is no idle phase, because the return from idle was reported as a surge.
Set the same value on `dip-ingress`, which labels the phase as planned.
Leave `DIP_WORKLOAD_MAX_HOURS=0`. The kill switch and the size limit remain.

## Evidence

- Staging samples, read only. All 9,973 windows of January 1 and 2 pass these
  conditions. They were recorded at offsets of 6 to 8 s. On December 31 the
  offset moved between 5 and 10 s, and 300 of 5,175 windows stay rejected.
- Unit tests. Steady offsets of 7, -7 and 5 to 6 s give the same incident and
  the same details as aligned clocks. A stepped clock, a faster clock, 301 s, a
  restart and a new process give none.
- A simulation of two demo cycles at an offset of 7 to 8 s finds exactly one
  incident per disturbance.

## Cost

The trial ran these phases for seven days. Its database stayed below 25 MB.
Target and generator used about 0.038 vCPU, against 0.009 in light mode, and
about 33 MB more memory. At USD 20 per vCPU and USD 10 per GB a month that adds
about USD 0.9 a month. Sample size and storage
do not depend on the load enough to change the estimate in ADR 0047.

## Rollback

Set `DIP_SCHEDULE=light` with a UTC end, or `DIP_WORKLOAD_ENABLED=0`. Deploy the
previous gateway to restore the strict guard.
