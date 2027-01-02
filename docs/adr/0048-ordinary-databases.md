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

**Numbers only, in one paste.** The owner already runs SQL once to create the
observer. That paste now also adds schema `dip` with three read-only functions.
They return identifiers, counts, times and wait states of the current database.
A stolen observer password no longer exposes SQL text, which it does with
`pg_read_all_stats`.

- Role `dip_stats` owns the functions, holds `pg_read_all_stats` and cannot log in.
  A superuser does not own them, so a replaced object in the extension's schema
  cannot run with more rights than reading statistics.
- The search path is fixed and the bodies take no arguments. Only the observer may
  execute them.
- It works for an admin without superuser rights, if that admin may grant
  `pg_read_all_stats`. The temporary right to hand the functions over is withdrawn
  in the same transaction.
- It creates the extension `pg_stat_statements` only when the server has the library
  loaded. Loading it needs a server setting and a restart, in any design.
- `dip/observer-remove.sql` undoes it, or changes nothing when the login is still
  used by another database.
- Names end in `_v1`. A later Agent that needs other columns adds new functions.

The Agent uses the functions when all three are present, otherwise the grant below.
The Workspace only displays the SQL. It never runs it and never asks for a password.

**The direct grant stays as an alternative.** This amends ADR 0022, which
excluded customer databases. The product owner allowed it on 2026-12-25 with
these conditions.

| Condition | Enforcement |
|---|---|
| Off by default | `dip/observer.sql` does not grant it to the observer. The Agent never grants anything |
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
- **Only the grant.** One line, but it exposes SQL text of the whole server to the
  observer login.
- **Connecting as the application's login.** It sees its own statements without a
  grant, and gives the Agent write access.
- **Reading server logs.** They can hold SQL text with values.
