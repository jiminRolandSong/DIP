# ADR 0007 · A private dual-engine workspace

Accepted for M8–M12 within the synthetic lab.

Use two mounted FastAPI applications in one process. Each has a collector, a bounded pool, a fixed alias and its own advisory lock. Both use the existing PostgreSQL repository at revision 0004. The primary worker alone prunes expired data globally. Preserve default PostgreSQL URLs. Put MySQL under /mysql. Authorization follows the mounted application. A request cannot specify a host, SQL, account, or target override.

Prefer a second engine with explicit limitations over implying parity. MySQL 8.4 Performance Schema supplies server-wide explicit commit and rollback statement counts and cumulative elapsed time for lab digests. Neither transaction semantics nor elapsed time are interchangeable with PostgreSQL. The digest identity includes first observation time. Boot time is inferred from integer uptime, and increases in lost digests invalidate comparisons. Invisible resets and disabled instrumentation remain possible. Treat the pinned synthetic configuration as the only supported target.

Keep EXPLAIN and index creation outside observation. A short-lived runner verifies its grants, database and fixture marker before creating a session-local temporary table. It exports only a timestamp and two typed measurements through a local volume. No plan text, query or parameter enters telemetry. The UI shows estimated work separately from measured round trips.

Run the statistical calculation on the displayed window. A robust straight line is cheap to reproduce, easy to test and can abstain when intervals are missing. This does not establish prediction accuracy on other workloads.

Extend ADR 0005 with an opt-in local model that orders two verified observations. It never supplies facts, actions or identifiers. Only static questions and formatted aggregates enter the private inference network. The fixed local HTTP destination accepts no redirects. Use a single in-flight request and deterministic ordering on failure. The normal lab works without a model or model download. No model quality advantage has been demonstrated.

Use operator-issued random credentials in the trusted loopback lab. Offline user administration avoids an administrative network endpoint. This does not meet requirements for remote multi-tenancy. A hosted version would need independent security review, identity lifecycle, audit, TLS and resource budgets.
