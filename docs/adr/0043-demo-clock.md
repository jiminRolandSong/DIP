# 0043 · Local rates during clock divergence

Accepted for the single synthetic PostgreSQL gateway only.
[ADR 0049](0049-steady-clock-offset.md) replaces the block on its incident rules.

Two clocks can advance at the same rate while disagreeing on UTC. A
transaction counter needs elapsed time. Incident correlation also depends
on trustworthy wall time. Preserve the five-second guard in shared history,
health, private APIs, performance analysis and incident detection.

In the public projection only, reconsider a clock rejection involving a
wall offset over five seconds. Require three available observations in
adjacent slots. For each of the two intervals require

- identical engine, process epoch, restart, reset and counter scope
- nondecreasing commits and rollbacks
- monotonic elapsed time from 14.5 through 15.5 seconds
- both whole-second clocks advancing 14 through 16 seconds and offset
  changing by at most one second.

Use actual monotonic elapsed time for the newest delta. A skipped slot,
reset, failed poll or jump breaks the chain. This cannot prove clock
synchronization or exclude small collection delays. Never alter timestamps.
Require comparable statement groups across every ranking interval and
suppress a mean on missing, truncated, evicted or regressing counters.

The optional live view field `clock` describes the latest fresh interval.
`relative` means local rates are available and `unstable` means they are
withheld. It expires at 45 seconds. No host names, offsets or raw samples
are added to the wire. The historical point tuple stays unchanged.
Incident rules still need a complete clean window after recovery.
