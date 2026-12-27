# 0030 · Add an optional PostgreSQL health block to private observations

Accepted for isolated synthetic trials.

Keep v2 transaction counters and timestamps as the basis for uptime and
TPS. Attach an optional, strictly numeric PostgreSQL counter block with
a closed size error enum. Read database totals under the existing observer
role and isolate optional queries with savepoints. Run the more expensive
size query at most once every five minutes per continuous process.

Reuse t007 JSONB, source and revision filtering, signed-in session checks
and bounded reads. Compute interval values on demand instead of persisting
a second series. A one-hour response stays below the existing 501-row
limit including its baseline. Missing data stays visible. This keeps
the managed schema stable while increasing payload size.

The extension is opt-in for the generic CLI. The two synthetic workspace
launchers request it. Public gateway ingestion refuses the extension.
Upgrade private readers before enabling it. A future storage migration
requires measured evidence and a separate decision. See the
[measurement and rollout gates](../M26_HEALTH.md).
