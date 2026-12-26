# Open issues and verification criteria

Reviewed against `0c53001` (PR #50). Change a status when the corresponding
evidence is available. See the [handoff](SESSION_HANDOFF.md) for priorities.

| Question | Current evidence | What closes it |
|---|---|---|
| Which operator version is running? | The latest successful Railway production DIP deployment checked on Dec 26 was [M3 d4894d6](https://github.com/jiminRolandSong/DIP/commit/d4894d6) on 2026-12-13 UTC. Manual releases may be absent. | Read the active Railway deployment metadata and source settings. If the build lacks a SHA, match its image or deployment receipt to the release record. |
| Can a restart extend the workload? | A process-relative limit starts over. [PR #48](https://github.com/jiminRolandSong/DIP/pull/48) added optional DIP_WORKLOAD_UNTIL. The existing trial retained the previous image. | Verify the original absolute stop time, restart history and actual stop independently. For future runs verify both the deployed image and UTC deadline. |
| Did collection remain continuous? | The public incident log resets on gateway restart. PR #52 verifies 5,760 stored slots. Original receipt and queue drops remain open. | Reconcile the trial interval with distinct stored slots, gaps, duplicate events, queue drops and restart times. |
| Is unattended retention safe to enable? | The scoped installer and managed creator exception were merged in #40 and #42. Staging t007 lacks demo_scope and prune_demo. Existing data prevents fresh enrollment. | Follow [ADR 0023](adr/0023-demo-retention.md) for independent identity checks, role guards, restore evidence, operating approval and alerts. Never substitute global cleanup. |
| Is continuous hosting affordable? | The [cost model](M23_COST_MODEL.md) contains projections. | Measure all services, storage, network and Worker requests over the trial. Reconcile with the provider forecast against the USD 15 monthly budget. |
| Can external users connect their own databases? | The public connection flow is a preview. The M22 rehearsal used one Docker host. | Independently verify two sites and recovery before claiming that coverage. Public enrollment requires separate scope and security review. |

Resolved in source: the old live checker rejected the expanded response.
Use the checker from #48 or later with a matching gateway. A version mismatch
can invalidate a check even when the collector is healthy.
