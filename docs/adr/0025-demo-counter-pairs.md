# 0025 · Bound demo counter cleanup to expired observations

Proposed for isolated tests only. Amends ADR 0023. The t004 receiver
also writes counter_sample for successful increasing samples. Both tables
contained 5,760 slots during the aligned staging window. The t007 migration
does not install prune_demo. On Dec 26 neither the function nor demo_scope
was present in staging. The existing installation is ineligible.

Preserve fresh enrollment, role checks, locking and the 168-hour threshold.
In the same statement delete at most one matching counter for each deleted
available observation. Match installation, slot and both decimal counter
values. The counter primary key limits cardinality. Keep the return value
in observations (up to 1,000 observations and 1,000 matching counters).
Never sweep orphan counters. Investigate unmatched growth independently.
A new isolated restore checks scope including enrollment time, function
definition, schema revision and privileges with roles created from scratch.

For a future release require independent review, a fresh synthetic identity,
a protected enrollment record, a separately approved archive and restore
test, and explicit approval for installation and scheduling. Never attach
the existing stream retroactively. Resolve existing history separately.
Keep all ADR 0023 monitoring and stop conditions. A failing transaction
rolls back both deletes. Recovery after commit requires an approved restore.
