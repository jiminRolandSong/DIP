# PostgreSQL agent · local synthetic preview

## Rehearse locally

Use Linux, local Docker, OpenSSL and Python 3.12. From the repository root
run `uv sync --locked`, then run these disposable tests independently.

```sh
PG_MAJOR=16 bash lab/check-preflight.sh
PG_MAJOR=18 bash lab/check-preflight.sh
```

Each creates a temporary PostgreSQL target and a loopback TLS acknowledgment
fixture. Checks include inherited privilege rejection, role collision,
overprivileged observer, certificate mismatch, profile overwrite refusal,
restricted collection, query groups on a default database, TLS-only diagnostics and authenticated fixture
heartbeat and sample receipt. The fixture does not exercise hosted auth.

## Prepare a dedicated lab database

Review the target and PUBLIC grants with the DBA. In a fresh synthetic
cluster only, connect as DBA to the intended database and use psql.

```sql
\\i dip/observer.sql
\\password observer
```

The script creates a new cluster role and grants CONNECT to the selected
database. Use SCRAM and restrict the role to that database and the Agent
address in the server access policy. Review other databases accessible
through PUBLIC. No customer SQL, application table grants, monitoring role
or extension installation is required. Read-only session settings are an
additional guard, not a substitute for auditing grants.

The probe accepts TEMP that comes only from PUBLIC, the PostgreSQL default, and
prints a warning. It refuses superusers, role or database creation, replication,
RLS bypass, CREATE on the database or any schema, a direct TEMP grant and
membership in other roles. It names what it found. Databases upgraded from
PostgreSQL 14 or older often let PUBLIC create in schema public. Assess other
users before revoking anything on a shared database. Never reuse an existing
observer role or bypass checks.

### Query statistics

Query groups need two things. Without them DIP shows transactions only and the
query page names the missing one.

1. `pg_stat_statements` in shared_preload_libraries, a restart, then
   `CREATE EXTENSION pg_stat_statements` in this database. Any schema works.
   `dip/observer-functions.sql` creates the extension when the library is loaded.
2. Access to the numbers of other logins. Run `dip/observer-functions.sql` as an
   admin after `dip/observer.sql`. Both can be pasted together into any SQL client,
   and the Workspace shows them under **Prepare PostgreSQL**. The functions never
   return SQL text. For a second database on the same server, run only the functions
   file there and grant the observer CONNECT.

`dip/observer-remove.sql` removes everything again. `deploy/observer-stats.sql` is a
shorter alternative with a larger risk, explained in that file.

DIP compares at most the 100 groups with the most total execution time since the
last statistics reset. The page says when the list is partial.

## Install a profile

Run as a dedicated unprivileged user. Use a trusted private parent outside
Git on an encrypted local filesystem. Use owner-only password and token
files, separate public CA certificates and an existing synthetic receiver
token. Never put secrets in arguments, version control or environment.
This command creates a profile and a data directory. It installs no daemon.

```sh
./dip-agent install "$HOME/.dip-lab" \\
  --host db.test --port 5432 --database demo \\
  --endpoint https://receiver.test \\
  --password-file "$HOME/private/password" --token-file "$HOME/private/token" \\
  --target-ca "$HOME/private/target.crt" --cloud-ca "$HOME/private/cloud.crt"
./dip-agent doctor "$HOME/.dip-lab"
./dip-agent doctor "$HOME/.dip-lab" --receiver-tls
./dip-agent status "$HOME/.dip-lab"
```

Doctor checks configuration and probes the target read-only. Optional
receiver TLS checks server identity without a bearer token or sample.
Restricted activity and absent statement statistics limit visibility.
A denied result requires permission review. For unavailable check DNS,
port, observer authentication and TLS identity. Do not disable TLS.
Status reads local metadata only. It returns 1 until a recent accepted
heartbeat with available collection and no storage error, 2 on setup
errors. A recent heartbeat does not prove the process is still running.

Only for an explicitly authorized synthetic receiver, run
`./dip-agent run "$HOME/.dip-lab" --once` for delivery or omit --once for
foreground operation. An existing queue may also be replayed. Use
--disk-log to emit local size summaries at most once per 15 minutes.
Do not redirect an existing volume to another destination. No automatic
startup, update, scheduled job or cloud release is part of this preview.
