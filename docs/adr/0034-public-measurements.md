# 0034 · Publish bounded evidence from one synthetic PostgreSQL installation

Accepted for isolated tests. Extends ADRs 0019, 0021, 0022 and 0024.
No deployment, new grant or permanent retention is approved.

The signed staging ingress can opt into M26 and M27 blocks for its one
pinned synthetic token. The hosted Agent separately opts in on the fixed
lab target. A token fingerprint authenticates a sender. It cannot attest
to the origin of measurements. Verify exclusive control of this token and
the target before rollout. Never share it with personal installations.
Other gateways keep rejecting these blocks. The Receiver must accept
the unchanged signed submission with 201 before projection. Duplicates,
revocations and failed writes cannot update the view.

Allow only aggregate counters, durations, closed quality codes and edges
renumbered within one sample. No SQL, names, PIDs, UUIDs, keys, raw errors,
addresses, private alerts or owner actions. Expire the snapshot at 45 s.
Keep four rolling bitsets for seven days of coverage. Historical lock
graphs are never published. A restart loses the view and its coverage.
Revocation stops fresh data but cached aggregate history can remain
visible for seven days. Emergency withdrawal requires blocking public
reads and clearing process memory through an approved restart.

Use the existing single-replica feed and no database reads per viewer.
Avoid a second reader credential, public history API or backend AI key.
The response stays within 8192 bytes. Preserve the newest evidence and
mark history shortened to fit. See the [contract and gates](../M29_6_MEASURED.md).
