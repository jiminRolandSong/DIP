# 0032 · Reconstruct incidents from private revision history

Accepted for isolated synthetic testing.

Read the authorized event list and the current revision's samples in a
single read-only repeatable-read transaction. This prevents combining an
old incident with a newly rotated installation. Reuse identity checks,
bounded functions, aggregate counters and sample-local graph labels.
Return derived data only. Copying samples into incident records would
extend their retention and duplicate sensitive telemetry. Consequently,
late samples can change the view and expired history cannot be recovered.

The optional personal bootstrap wraps the existing evaluator under the
same transaction lock. Preserve its scheduling, policies and cleanup.
Probe at most three indexed slots per eligible stream, with no additional
target SQL. Only database-wide consecutive evidence can change the lock
state. This trades detection coverage for fewer false alerts. A sustained
wait need not involve the same client. Unique incident and notice keys
provide idempotence. No new worker or external channel is introduced.

See [M28](../M28_REPLAY.md) for window semantics and compatibility.
