# ADR 0004 · Minute checkpoints and explainable evidence

Accepted for M3. Compute rules in the collector process after the independent sample commit. Only UTC minute endpoints enter the pending queue. Process up to four in order per poll while time permits. A missing endpoint has no assessment. A missing input within a window yields insufficient evidence.

Lock the endpoint and write its assessment, findings, evidence and completion flag together. Derive stable IDs from the sample, version, group and rule. A rollback leaves the endpoint pending. Persist per-group exclusions and distinguish insufficient evidence from a valid no-match. The shared boundary point closes the baseline and opens the current window. Only current interval ends count toward lock votes. Use only controlled top-level workload attribution. Suppress the lock rule if any current wait gauge is unknown. Evaluations and rankings abstain on truncated windows. No query text, engine identity or role OIDs leave the repository.

Retain exact inputs through composite group-point references. Expire assessments by earliest required slot before sample pruning. Rank on demand using measured tick differences. The preceding five minutes for an arbitrary selection can differ from a finding's original baseline. Reconsider preaggregation after M4 measurement. Threshold changes require a new rule version.
