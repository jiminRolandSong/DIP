# Execution plan

**State** — Owner approved Phase 1 only. M1 covers R1, R7 and R8, FastAPI health and connectivity, isolated PostgreSQL 16 lab, adapter, SQLAlchemy target schema, Alembic, Compose, Pytest, Actions and Railway configuration. Codex Cloud is primary development, GitHub is source control. No paid provisioning. Stop before M2.

## M1 evidence and decision

R1, R7, R8. PostgreSQL 16.16 on a disposable cluster with pg_stat_statements preloaded. A separate workload login ran a ten-second sleep. With default visibility the observer saw null state, wait type and query ID for that backend. Granting pg_read_all_stats exposed active state, Timeout and a non-null ID. Revoked the grant. Keep restricted defaults. This verifies visibility only, not lock attribution.

A fresh Compose project migrated to 0001 and reached readiness. All 13 Pytest cases passed. Reapplying the migration was safe and Alembic found no drift. The API distinguished restricted, available, denied and absent statement statistics. Individual target and repository stops returned 503 and restarts restored 200. See [security](docs/SECURITY.md) for grants and [deployment](docs/DEPLOYMENT.md) for remaining cloud gates.

Decision: submit M1 for review. No continuous service has been provisioned. Do not start M2 without approval. Record requirement IDs, fixture, results, unresolved risks and advancement decision for each future milestone against the [roadmap](docs/ROADMAP.md).
