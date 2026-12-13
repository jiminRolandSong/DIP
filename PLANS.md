# Execution plan

**State** — Owner approved Phase 1 only. M1 covers R1, R7 and R8, FastAPI health and connectivity, isolated PostgreSQL 16 lab, adapter, SQLAlchemy target schema, Alembic, Compose, Pytest, Actions and Railway configuration. Codex Cloud is primary development, GitHub is source control. No paid provisioning. Stop before M2.

## M1 evidence and decision

R1, R7, R8. PostgreSQL 16.16 on a disposable cluster with pg_stat_statements preloaded. A separate workload login ran a ten-second sleep. With default visibility the observer saw null state, wait type and query ID for that backend. Granting pg_read_all_stats exposed active state, Timeout and a non-null ID. Revoked the grant. Keep restricted defaults. This verifies visibility only, not lock attribution.

A fresh Compose project migrated to 0001 and reached readiness. All 13 Pytest cases passed. Reapplying the migration was safe and Alembic found no drift. The API distinguished restricted, available, denied and absent statement statistics. Individual target and repository stops returned 503 and restarts restored 200. See [security](docs/SECURITY.md) for grants and [deployment](docs/DEPLOYMENT.md) for remaining cloud gates.

Decision: submit M1 for review. No continuous service has been provisioned. Do not start M2 without approval. Record requirement IDs, fixture, results, unresolved risks and advancement decision for each future milestone against the [roadmap](docs/ROADMAP.md).

## M2 implementation plan (proposed, awaiting owner approval)

Scope covers R2 and R7. Preserve the M1 probe and restricted defaults. Use the [architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md) and [acceptance gates](docs/ROADMAP.md). Start only after explicit authorization. No analysis rules, dashboard, permanent statistics grants or hosting changes.

1. **Persistence and contracts.** Define immutable observations with UTC slots, monotonic elapsed time, process epoch, source generation, restart/reset markers, units and per-family quality. Migrate sample, database_point, query_group and group_point under migrator ownership. Enforce unique target/slot and generation-scoped group keys. Grant runtime only needed DML. Test upgrade, atomic rollback, retries after ambiguous commits and schema drift.
2. **Bounded collection.** Extend the adapter and fake with collect(deadline, capabilities). Use fixed read-only aggregate probes. Isolate optional statement statistics, exclude SQL text and mark missing visibility explicitly. Test restricted, absent and denied profiles. Measure statement scans at 100, 1,000 and 5,000 synthetic groups before choosing any cadence exception.
3. **Scheduling and recovery.** Run one lifespan-managed worker under a dedicated repository advisory lock. Stop on ownership loss. Schedule every 15 seconds on a monotonic clock, skip missed slots and enforce the 10-second cycle deadline with bounded retries. Reprobe after reconnect. Exercise two competing processes, forced timeout, clock changes, each database outage and restart during commit.
4. **Reads and retention.** Expose ordered /api/v1/metrics ranges, quality reasons, lag, last success and latest failure independently. Mark data stale after 30 seconds. Invalidate deltas across gaps, resets and scope changes. Prune seven-day history in bounded batches without deleting referenced inputs. Verify with synthetic clocks and boundary fixtures.
5. **Acceptance and stop.** Capture a ten-minute run with 40 unique healthy slots at default cadence. Separately document fault outcomes showing no overlaps, duplicate writes or false zeros. Verify retention, permission denials and leak checks. Record timing and storage growth, submit for review and stop before M3.
