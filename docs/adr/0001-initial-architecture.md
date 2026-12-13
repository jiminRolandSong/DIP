# ADR 0001 · Local modular monolith with an isolated telemetry store

**Status** — Accepted for M1. See [ADR 0002](0002-cloud.md) for hosting and access changes.

## Context

One developer needs a reproducible investigation spanning collection, comparison and explanation. Source privileges vary, counters can disappear and the act of monitoring can change the workload. An explanation must survive loss of a model service.

## Decision

Run one FastAPI process with a bounded scheduler, an engine adapter interface and pure analysis modules. Persist snapshots and versioned evidence in a separate PostgreSQL instance. Serve a static dashboard from the API origin. Use a separate disposable lab runner for writes. Release deterministic diagnostics first. See [architecture](../ARCHITECTURE.md) for contracts.

## Alternatives and consequences

- A queue and independent workers improve failure isolation but add delivery semantics and deployment work for one target. The shared process can lose samples during restart. Explicit gaps, unique slots and replayable analysis bound the damage.
- SQLite simplifies startup. PostgreSQL gives the project one database technology to operate and test, plus concurrent reads and transactional writer coordination. A second instance costs memory and still shares host resources. Benchmark observer impact.
- Storing telemetry in the observed database reduces setup but introduces writes, contaminates the experiment and removes history access during target outages. Keep credentials and storage separate.
- A metrics-first Grafana deployment accelerates basic plots. Relational evidence links and group-level comparisons are central here. A custom UI costs development time, so validate the API before building it.
- Model-first diagnosis introduces nondeterminism and disclosure risk. Rules can miss novel incidents but permit replay, explicit abstention and measurable tests.

## Revisit when

Consider a separate collector if measured contention breaks HTTP budgets after tuning, or independent deployment becomes necessary. Consider durable messaging only if missed polls become unacceptable. Reassess storage after the seven-day benchmark. Remote access, multi-tenancy or external model use require new trust-boundary decisions.
