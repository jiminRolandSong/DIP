# Security boundary

The supported environment is a trusted single-user workstation with disposable synthetic data. A local process or user with host access may read telemetry. No remote or shared-host deployment is approved.

## Identity and access

| Principal | Allowed | Excluded |
|---|---|---|
| Target observer | CONNECT to the lab database, approved statistics reads and required function execution | Object ownership, workload role membership, table writes, schema creation, temporary objects, administration |
| Lab runner | Seed and update a dedicated synthetic schema, hold bounded transactions | Repository access, arbitrary connection destinations |
| Repository runtime | Read/write telemetry, retention and advisory lock | DDL and target writes |
| Bootstrap and migrator | Provision their respective disposable database or repository schema | Runtime use |

Use distinct unprivileged logins. Provision separately. Review inherited and PUBLIC grants, including TEMP, schema CREATE and function EXECUTE. Use explicit read-only transactions, fixed schema-qualified projections, a trusted search path and bound parameters. Read-only mode alone cannot protect against every side effect. Disallow arbitrary SQL, EXPLAIN ANALYZE, statistics resets and extension installation by the observer.

**Visibility trade-off.** A separate observer may lack cross-role query identifiers. Start restricted and report unavailable attribution. For the isolated lab only, evaluate granting pg_read_all_stats to the observer if M1 confirms it is needed. This can reveal other sessions' sensitive statistics including SQL. Document the grant, limit it to the disposable cluster and revoke it after the experiment. Never silently broaden access. See PostgreSQL on [predefined roles](https://www.postgresql.org/docs/16/predefined-roles.html), [privileges](https://www.postgresql.org/docs/16/ddl-priv.html) and [read-only transactions](https://www.postgresql.org/docs/16/sql-set-transaction.html).

## Controls and verification

- Mount per-service local secret files outside version control with restrictive host permissions. No embedded passwords, command-line DSNs or credentials in manifests. Rotate by replacing the secret, recycling the connection and revoking the old credential. Use ephemeral CI credentials.
- Publish only the app on loopback. Keep databases on private Compose networks. Restrict Host headers, disable cross-origin access, serve local assets and reject mutation routes. Remote access requires a new review covering authentication, authorization and TLS.
- Use allowlisted fields at collection and serialization. Exclude query text, plans, parameters, user names, client addresses and raw exceptions. Log safe error codes, durations and correlation IDs. Treat opaque IDs as potentially linkable. Apply the [retention policy](DATA_MODEL.md).
- Lab writes require a dedicated Compose lab profile, fixed destination, matching disposable database marker and lab role. Fail closed before any write on mismatch. Cap clients and timeouts, always roll back the holder and close sessions. Never use an observer connection for simulation.
- Test with synthetic canaries in credentials and SQL. Inspect logs, stored fields, errors and API responses for leaks. On exposure stop collection, revoke credentials, remove affected local artifacts and repeat the canary test before resuming. No external model calls in MVP.
