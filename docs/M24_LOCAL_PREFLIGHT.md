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
restricted collection, TLS-only diagnostics and authenticated fixture
heartbeat and sample receipt. The fixture does not exercise hosted auth.

## Prepare a dedicated lab database

Review the target and PUBLIC grants with the DBA. In a fresh synthetic
cluster only, connect as DBA to the intended database and use psql.

```sql
\\i deploy/observer.sql
\\password observer
```

The script creates a new cluster role and grants CONNECT to the selected
database. Use SCRAM and restrict the role to that database and the Agent
address in the server access policy. Review other databases accessible
through PUBLIC. No customer SQL, application table grants, monitoring role
or extension installation is required. Read-only session settings are an
additional guard, not a substitute for auditing grants.

The probe refuses inherited TEMP or CREATE and public schema CREATE.
Default PostgreSQL databases often grant TEMP through PUBLIC. The isolated
fixture revokes TEMP for its test. Never copy that change to a shared
database without assessing other users. If rejected, stop setup and review
a dedicated target. Never reuse an existing observer role or bypass checks.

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
