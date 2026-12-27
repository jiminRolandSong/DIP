# M27 · PostgreSQL sessions and locks

## Using the private workspace

Follow the [local M25 steps](M25_WORKSPACE.md). Select **Sessions & locks**
on a database card as the owner or an active viewer. Refresh for the latest
hour or step through older hours. Expand a sample to see its evidence.
M25.5 remains a private [rehearsal](M25_5_CLOUD.md) pending separate approval.

The card separates current database connections, including the observer,
from visible client sessions, excluding the sampling connection. With the
default observer, other users' activity is normally hidden. A restricted
sample can therefore show database connections and no session breakdown.
This is expected. Do not grant broader privileges to remove that warning.
The isolated TLS test below demonstrates contention without a wider grant.

## Reading a snapshot

- Active includes statements waiting on a lock. Idle excludes idle transactions.
  Idle in transaction includes aborted transactions awaiting client action.
  Other counts remaining visible client states. Background workers are excluded.
- A long statement is active with at least 60 seconds since query start.
  A long transaction has at least 60 seconds since transaction start.
  Thresholds are inclusive. Ages use PostgreSQL time. Statement age includes
  waits and is not CPU time. The oldest statement and oldest transaction
  may belong to different clients.
- A directed arrow goes from blocker to waiter. S1 and S2 are ordinals
  valid for one sample only. PostgreSQL can report conflicting locks and
  sessions ahead in a wait queue. The leading blockers have the greatest
  observed number of distinct direct waiters. Ties are preserved. A leader
  is not necessarily the root cause.
- Lock wait time comes from an ungranted lock's waitstart in milliseconds.
  Missing timestamps stay unknown. Transaction age is shown separately.
  For an idle blocker, check client transaction boundaries before considering
  intervention. There is no query execution, cancellation or termination UI.
- Incomplete means that detail may have changed or disappeared during
  collection, was hidden, exceeded a cap, or failed. A prepared transaction
  or a blocker outside the database can leave an unresolved wait.
- Each timeline mark is a 15-second sample. Missing, failed and unsupported
  polls do not contribute to the measured denominator. A restricted subset
  can still miss waits. Short waits can fall between polls. Sample counts
  do not yield incident durations. Live data older than 45 seconds is stale.

## Contract and compatibility

The authenticated page `/sessions/{source}` and JSON endpoint
`/api/v2/installations/{source}/sessions` use the existing current-revision
history function. An optional UTC epoch `end` selects a historical hour
within the seven-day read window. Responses contain at most 240 slots.
Only the active installation's workspace may read it. Disabled members and
revoked installations lose access. Query groups and event identities are
excluded from the session projection.

The v2 extension is optional. The two private shop launchers enable it.
The generic CLI accepts `./dip-agent run DIRECTORY --health --sessions`.
Upgrade the private receiver and workspace before the agent. Keep manual
signature verification and drain pending events before rolling back readers.
Older agent samples appear as not collected. The public demo gateway refuses
the field. MySQL, hosted senders and the managed migration chain are unchanged.

## Verification and cost

- Run `uv run pytest -q tests/test_sessions.py tests/test_gateway.py` for
  closed fields, thresholds, tied blockers, missing evidence, timeout
  isolation, legacy samples and the public boundary.
- Run `bash lab/check-managed.sh workspace` on an isolated Docker host.
  Two disposable clients using the same restricted test role hold and
  wait on a transaction-scoped advisory lock. The third connection observes
  the pair read-only. The check verifies real Agent delivery through TLS,
  viewer access, disablement and role isolation. Locks end with the fixture.
- Run `uv run python -m lab.check_personal` for cross-workspace exclusion
  and restart. The existing PostgreSQL 16 and 18 Compose matrix checks
  cross-role visibility before and during the temporary synthetic grant.
  No runtime grant was added.

In a local PostgreSQL 18 trial with one blocking pair, 20 repeated session
probes on a warm connection took 5.16 ms at p95 and 8.46 ms at maximum.
This excludes connection establishment, other probes and delivery. This
small fixture does not bound overhead on busy servers. The optional probe
uses a 500 ms budget within the overall collection deadline. Only lock
waiters trigger lock details, capped at eight blocker lookups and 16 edges.
Timeouts and errors are isolated by savepoints.

PostgreSQL JSONB size differences against the same observation without
the session field were 28 bytes for restricted status and 440 bytes for
one edge. At 40,320 samples those constant scenarios would add 1.13 MB
and 17.74 MB per week respectively. More edges can cost more. These are
payload estimates only. Measure indexes, page allocation, WAL and actual
workload before approving capacity. No extra history table, retention job,
live deployment or production workload is part of M27.
