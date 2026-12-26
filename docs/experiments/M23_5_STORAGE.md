# M23.5 storage experiment

Synthetic staging snapshot, 2026-12-26. One revision, 6,326 observations.
The database measured 31,798,963 bytes. Total observation relation size
19,259,392 (including 868,352 index bytes), counter samples 745,472.
Database minus both relations gives 11,794,099 shared bytes. Mean stored
payload 2,100 bytes. Combined relation allocation averages 3,162 bytes per
slot, approximately 18.22 MB per day at 15 seconds. This is a snapshot,
not a measured steady state after vacuum and retention.

Run python -m lab.sparse_trial for seven-day decimal MB including shared
bytes once. With 1, 3, 5 and 10 equivalent streams expect 139.30, 394.31,
649.32 and 1,286.84 MB. Three leaves less than 6 MB before the 400 MB
warning. Plan for at most two equivalent streams pending churn tests.
Five requires about 39% lower per-stream physical allocation before
additional maintenance headroom. ADR 0023 only covers one demo installation.

[Aggregate query](../../lab/m235_repeats.sql) finds 140,447 candidate
repeats among 172,800 group observations (81.3%). The lab codec only
references unchanged groups at the same position, resets every five minutes
and on gaps and counter boundaries. Explicit null placeholders retain order.
Decode from a checkpoint in one trusted stream. This prototype assumes intact
input and must never be used on independent, reordered or untrusted batches.

Run pytest -qs tests/test_performance.py -k sparse. A 25-frame fixture
with six changing and 24 idle groups fell from 77,423 to 34,655 compact
JSON bytes. All fields, ranking and findings survive reconstruction.
This is a serialization result. PostgreSQL already compresses JSONB.
Keep the current store until a disposable physical replay measures heap,
TOAST, indexes, read latency, late inserts and pruning across checkpoints.
A durable design must validate predecessor identity and promote the first
retained frame before deleting its dependencies. No runtime codec enabled.
