# Research questions

Resolve these with synthetic measurements. Each row identifies a decision that could change.

| Gate | Question and experiment | Decision |
|---|---|---|
| M1 | Which query IDs and wait fields are visible to an independent observer with default grants versus pg_read_all_stats? Compare against known lab activity. | Keep restricted defaults. If required, use documented lab-only visibility for the attribution experiment. |
| M2 | How expensive is scanning statement statistics as distinct groups grow? Compare 100, 1,000 and 5,000 groups with identical call rates. | Increase query sampling interval or narrow scope if the poll budget fails. Recalculate window coverage. |
| M3 | Can selective resets or eviction produce plausible but incorrect deltas? Replay resets with rapid counter regrowth. | Mark ambiguous intervals and document undetectable cases. Consider stronger source markers before broader use. |
| M4 | How often do sampled waits miss incidents? Sweep 5, 15 and 35 s holds at multiple offsets. | Publish detection limits. Change cadence only after overhead testing. |
| M4 | Does cumulative top-100 selection hide a new expensive group? Introduce a late slow query after 150 active groups. | Evaluate rotating coverage or full bounded snapshots if recall is poor. |
| M5 | Do indexed reads and batched retention meet budgets at seven days? Inspect query plans on the repository only. | Tune indexes first. Consider rollups or partitioning only with measured need. |
| M6 | Does generated prose improve correct interpretation over templates? Compare blinded synthetic cases for correctness, time and unsupported claims. | Retain templates if accuracy falls or evidence cannot be verified. |
