# M28 · Private incident replay

In the [local workspace](M25_WORKSPACE.md), open **Notification center**
and select an incident. Owners and active viewers can read the same
organization's events. Only owners can acknowledge on the workspace
home page or change policy. The private hosted profile remains a
[rehearsal](M25_5_CLOUD.md). No new public route or outbound delivery.

## Reading the timeline

- M28.1 combines signal loss, observation failure, delayed delivery and
  sustained lock waits under the existing incident ID. Timestamps are UTC.
  Opening, acknowledgement, closure and notice delivery are separate.
  Duration measures server open time. Disabled means policy closure.
- M28.2 shows up to five minutes either side of onset or closure. Onset
  is the first triggering lock slot or the detection slot for other rules.
  The closure slot is floored for navigation. Slots starting before the
  actual close time remain in the incident. Use history links to investigate
  the middle of longer incidents. Live windows end at the current slot,
  which may still be arriving. Refresh to include late arrivals.
- M28.3 uses [health history](M26_HEALTH.md) for transaction rates,
  connections and cache hit ratios. Expand a row for query performance
  ending at that slot. History reflects retained samples as read today.
- M28.4 reuses [session snapshots](M27_SESSIONS.md). A visible blocker
  number means something only inside that row. Gaps, partial graphs,
  restricted privileges and unsupported agents limit conclusions.
- M28.5 compares arithmetic mean TPS before, during and after within the
  selected window. Each phase needs at least three valid rates and no
  gaps. The first displayed delta may use one preceding sample. Rates
  are assigned to their ending slots, so a boundary interval may straddle
  the event. A zero reference suppresses percentage change. Peak waiters
  use available database-wide counts only. Prior activity might already
  be degraded. Correlation alone cannot identify a cause.
- M28.6 filters up to 400 incidents, open first, with delivery timestamps
  from the latest 100 notices. Acknowledged is an open substate. Muting
  suppresses new notices during the mute. Existing policy and dispatch
  behavior still apply. Closed incidents can outlive seven-day samples.
  The inherited closed-incident cleanup horizon is 30 days.
- M28.7 requires three adjacent 15-second database-wide snapshots with
  positive waiter counts to open and two adjacent clear ones to recover.
  Each candidate needs a fresh stream, timely receipt, comparable clocks,
  epoch and restart continuity. Repeated evaluations cannot create another
  open incident or duplicate a transition. Throughput changes alone never
  trigger this rule. The default observer often lacks full visibility.
  Keep its grants unchanged. A missing or restricted sample cannot clear
  contention. Short events may be missed between evaluations.
- M28.8 checks the authenticated HTML and JSON paths in isolated labs.
  GET `/incidents?status=all` supports open, acknowledged, recovered and
  disabled filters. GET `/incidents/{id}` and `/api/v2/incidents/{id}`
  accept `focus=onset` or `focus=closure`. Unavailable incidents and
  closure requests on active incidents return 404.

## Verification and rollout

Run these sequentially on an isolated lab host with Docker and uv.

```sh
uv run pytest -q tests/test_replay.py tests/test_sessions.py tests/test_alerts.py
uv run python -m lab.check_personal
bash lab/check-managed.sh workspace
```

The unit case models 320 to 42 TPS, a drop of 86.875 percent.
The local transaction fixture exercises visibility, gaps, muting and
deduplication. The TLS lab attaches a synthetic closed event to a real
shop lock snapshot and checks viewer disablement and revocation.
Neither test measures production scale.

The lock rule is installed only by the optional empty-store personal
profile. Never rerun that bootstrap on an existing store. Earlier stores
can replay existing rules with the new reader. An existing-store upgrade
needs a separately reviewed migration and reader-first rollout. Do not
deploy or roll back to a reader that cannot interpret contention events
while those events remain. No Agent update, new retention job or hosted
change is part of this work. See [ADR 0032](adr/0032-private-replay.md).
