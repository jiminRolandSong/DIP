# 0048 · Observe an ordinary PostgreSQL database

Accepted for isolated validation on 2027-01-03. Nothing is deployed. Connecting
a real customer or personal database still needs separate approval.

## Context

A fresh PostgreSQL 16 showed two faults outside the synthetic demo.

1. Query groups were read only for a role named `workload`. Any other login
   gave an empty list with the status available and no explanation.
2. The probe refused every default database, because PUBLIC holds TEMP.

Two more would have kept the analysis empty after fixing these. A list with
more than 100 groups was never compared, and the extension was expected in
schema `public`.

## Decision

**All logins except the observer.** Group by database, login and query ID.
Lock waits match on login and query ID together. Keys stay keyed hashes. The
query text is still never requested.

**TEMP through PUBLIC is a warning.** It cannot change existing data and DIP
sessions are read-only. The remaining risk is disk use by someone who holds the
observer password. A direct TEMP grant, or one through another role, is refused.

**Write paths stay refused, and two checks are stricter.**

| Refused | Before |
|---|---|
| Superuser, role or database creation, replication, RLS bypass | Same |
| CREATE on the database | Same |
| CREATE on any schema | Only `public` |
| Membership in any role except `pg_read_all_stats`, `pg_monitor`, `pg_read_all_settings` and `pg_stat_scan_tables` | Only `workload` |

PostgreSQL 15 and later no longer let PUBLIC create in schema `public`. A
cluster upgraded from 14 or older usually keeps that grant and is refused until
the owner removes it. The local check and the Windows installer name the cause.
The cause is not sent to the Workspace, so that page points to the local check.

**Statistics access on an owner's database.** This amends ADR 0022, which
excluded customer databases. The product owner allowed it on 2026-12-25 with
these conditions.

| Condition | Enforcement |
|---|---|
| Off by default | `deploy/observer.sql` does not grant it. The Agent never grants anything |
| The database owner opts in after reading the risk | A separate file, `deploy/observer-stats.sql`, states the risk and the undo |
| No write or administrator right | `SET FALSE`, no admin option. Table reads and SET ROLE are tested as refused |
| No SQL text read or sent | The adapter does not select it. The lab scans the packet |
| Revocation and restricted mode tested | The lab revokes between and during samples |

Production, Supabase and the product owner's personal project databases remain
excluded.

**Partial lists are compared.** Groups present in every sample of the window are
comparable no matter what was cut off. Others are excluded as before. The page
says that the list is partial. Rule version is now 3. The public live page still
withholds its ranking for a partial list.

**No silent gaps.** The query page and the connection page explain restricted,
absent, refused, switched off, empty and partial statistics with a next step.
This uses fields already in wire v2, so the receiver needs no change.

## Consequences

- The list ranks by total time since the last statistics reset. On a server with
  long history a newly slow query can take time to enter the top 100.
- Statements by administrators and maintenance logins in the same database are
  counted too.
- Frequent evictions from pg_stat_statements still withhold the comparison.

## Alternatives

- **A configurable login name.** Rejected. Most databases have several, and a
  wrong name brings back the silent empty list.
- **Security definer functions.** Narrower than `pg_read_all_stats`, but they add
  objects to the owner's database. Reconsider if owners reject the grant.
