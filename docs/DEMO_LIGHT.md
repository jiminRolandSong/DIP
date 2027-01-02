# Public demo activity and clock review

[Decision](adr/0045-light-demo.md) · [Rate rules](M29_17_CLOCK.md)

## Evidence and limits

On January 2, 2027, a read-only aggregate of the synthetic store showed
daily median target timestamp minus receipt changing from -0.85 s on
December 26 to +4.82 s on January 2 (partial endpoints). Agent wall time
minus monotonic time varied by less than 0.3 s across daily medians.
In the latest 48 hours, receipt minus Agent observation had 12-hour
medians of 2.14–2.42 s. This includes polling, transport, host offsets
and whole-second rounding. Target drift is plausible. These numbers
cannot identify a particular host or prove a time synchronization failure.

With explicit operational authorization, compare UTC on target and Agent
hosts against a common trusted reference. Light mode logs an approximate
target minus runner midpoint offset and round trip in milliseconds every
60 reads. Use low-latency samples and allow half the round trip plus
measurement error. The runner is a third clock, not the Agent. Escalate
persistent host drift to the provider with UTC windows and aggregate
offsets. Do not change container clocks, rewrite history or relax guards.
Require six clean minutes and enough comparable calls before interpreting
incidents. Check new episodes only with a controlled isolated fixture.

## Operator handoff

1. Preserve the finished trial and archives. Check for concurrent deployments,
   actual image revisions, target schema, rollback versions, and total spend.
   No new infrastructure, schedules or deletion. A January 2 snapshot showed
   a Railway projection of USD 12.05 before tax. USD 7.95 is the maximum
   remaining under USD 20 before all other costs, not a workload estimate.
   The observation relation used 142,098,432 bytes for 46,974 observations.
   At 15 s cadence that implies roughly 17.4 MB/day or 523 MB per 30 days
   before other growth. Verify actual free space and approved retention
   before continuous service. Stopping load does not stop Agent receipts.
2. After merge and deployment authorization, verify the two deployed M29.17
   baselines separately. Apply only reviewed differences. Deploy compatible
   static assets first and the synthetic gateway second. Preserve bindings,
   signatures and TLS. Omit the ingress DIP_SCHEDULE to show measured
   statement activity instead of the old trial calendar.
3. Stage the reviewed workload image with DIP_WORKLOAD_ENABLED=0.
   Use staging dip-workload only, with the existing isolated identity,
   credentials, CA and existing synthetic.demo_row fixture. Set DIP_SCHEDULE
   to the exact string light on this service only. Keep a conservative
   DIP_WORKLOAD_MAX_MB. Set DIP_WORKLOAD_MAX_HOURS=1 and an absolute
   DIP_WORKLOAD_UNTIL in UTC (YYYY-MM-DDTHH:MM:SSZ) 15 minutes ahead for
   the first supervised run. Check the image and all values before enabling
   with DIP_WORKLOAD_ENABLED=1. Never run the old generator with a new expiry.
   Each iteration checks the switch and rotates one of four small reads,
   waiting two seconds after each read. Control statements also contribute
   to tracked statistics. No injected contention or artificial delays.
4. Observe at least seven minutes. Check HTTPS, payload size, new 15 s
   samples, means, rankings, warnings, queue and loss, and small and large
   screens. Verify expiry and quiet status. A missing sample or reset must
   not look idle. Review costs and remaining storage before any longer run.
5. On regression disable light mode, verify exit and keep the old workload
   disabled. Roll the gateway back before the assets. Never restart the trial.

## Isolated validation

PostgreSQL 18.7 on a Unix socket, read-only workload role, synthetic table
and real pg_stat_statements deltas sampled every 15 s for 90 s. The test
fed those counters into the gateway with simulated 7 s skew, fixture
identity and transaction counters. The first mean was 0.054 ms at 30 s.
Five ranked groups appeared at 75 s. The final mean was 0.038 ms.
This exercises the read loop and projection, not production TLS or host
clock correction. Unit tests cover six-minute incident recovery, stale
data, truncation, shutdown, storage and read-only checks.
