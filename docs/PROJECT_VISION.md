# Project vision

A developer running a repeatable database experiment should be able to answer three questions from one time window.

1. Did database time grow because there were more calls or because each call took longer?
2. Which statement group contributed most to the increase?
3. What observations support an explanation, what remains unknown and what should I check next?

The first demonstration uses a synthetic order update. A lab transaction holds a row while another session updates it. A developer follows the blocked-session timeline to a completed statement's higher mean time and compares recovery with a clean run. A separate volume-only run tests whether the system can avoid blaming contention.

## Success

A second developer can reproduce that comparison from a seed and run manifest, inspect the arithmetic without a model, and tell when collection was incomplete. The same evidence should be usable through HTTP or the dashboard.

## Boundaries

Synthetic experiments in Compose, eventually on private Railway infrastructure. No production connections, customer data, automated tuning, query replay from logs, fleet management or claims of proving causality. Distributed-systems concerns enter through independent failure of source and repository, partial observations, clock skew and retries. A distributed deployment is outside the first release.
