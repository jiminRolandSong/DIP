# M29.11 · One desktop setup for three locations

**Private beta candidate.** No installer or private cloud account is
available on the public demo. Use isolated synthetic fixtures only.
The [private Workspace](M29_10_PRIVATE_CLOUD.md) handles invitations,
aliases, installation tokens and first receipt. The PC runs the Agent.
[ADR 0039](adr/0039-desktop-locations.md) describes the trust boundary.

## Choose the endpoint

| Location in the Windows x64 wizard | What localhost means | Public CA path |
|---|---|---|
| Windows | A database on Windows. The bundled native Agent needs neither WSL nor a separately installed Python. | Absolute path on a local Windows fixed disk |
| WSL2 · Ubuntu | The Ubuntu distribution named Ubuntu, x64 24.04 with Python 3.12, system CAs and a non-root default user | Absolute path inside Ubuntu |
| Docker Desktop | An existing Windows loopback port mapped to the intended container | Windows path to the database CA |

Check the host mapping in Docker Desktop. For example, if **127.0.0.1:15432**
maps to container port **5432**, enter **15432**. A container with no
published loopback port is outside this path. For Docker inside Ubuntu
with a port reachable only there, select WSL. The wizard neither reads
the Docker socket nor confirms container identity. It never modifies
container networking or the firewall. Windows and WSL can both listen on
5432. Verify the server and certificate independently before typing a password.

### Engine requirements

- PostgreSQL 16, 17 and 18 use a dedicated [observer](M24_LOCAL_PREFLIGHT.md)
  with read-only checks. Review inherited privileges. Health and session
  visibility depend on the grants and server settings.
- MySQL 8.4 requires Performance Schema and the exact limited observer grants
  in the [synthetic fixture](../lab/mysql-init.sh). Its command totals are
  server-wide. Statement aggregates are scoped to the configured schema.
  Restricted grants cannot establish schema ownership or distinguish every
  empty schema from a typo. PostgreSQL health and locks do not apply.
- Both paths require a server certificate valid for localhost. Supply a
  public CA in PEM format. Keep private keys out of the wizard. It does
  not create roles, change permissions, configure TLS or support SQL Server.

## After an approved release

1. Sign in, register a safe alias and verify the installer publisher,
   checksum and private workspace address. Use a regular user on encrypted
   storage. Use a fresh local profile per installation.
2. Choose the location and engine. Verify the port, database or schema,
   CA file and observer password. **Test connection** performs a local TLS
   and permissions probe without a token, saved profile or telemetry upload.
   A successful probe says nothing about cloud delivery.
3. Enter the installation token and confirm **Install and connect**. This
   repeats the probe, creates the private profile and attempts one cycle.
   Use **Check first sample** in the browser. Only a matching fresh
   observation and heartbeat establish receipt.
4. Select **Start monitoring** to opt into 15-second collection. Leave
   the window open. **Stop monitoring** closes the control pipe. Allow
   in-flight work to finish. The Agent also requests shutdown on pipe loss.
   To resume, open the same reviewed package and choose the same profile,
   location and engine. No service, scheduled execution or autostart is
   configured.
5. If delivery is uncertain, check the receipt before retrying. Stop
   collection before rotating or revoking. Never reuse a queue for a new
   token. Existing M29.10 terminal and wizard profiles stay in their
   original directories. Use their original launcher or rotate explicitly
   and enroll a new profile. No automatic conversion is attempted.

Windows profiles are under `%LOCALAPPDATA%\.dip-desktop`. DPAPI
protects the profile record for the signed-in user. An owner and SYSTEM
ACL protects the directory, SQLite queue and public CA. Ubuntu profiles
use `~/.dip-desktop` with owner-only permissions. A compromised user
session can still access these files. Do not share a local account.
Database settings, tokens and passwords never enter command arguments.
The Agent presents its installation token to the private receiver through
HTTPS. No target credentials go to the provider.

## Engineering and acceptance

Build on Linux x64 using the [release procedure](M29_10_PRIVATE_CLOUD.md#private-service-and-release-gates).
The builder uses uv 0.13.9's pinned CPython 3.12.16 Windows runtime,
hash-checked wheels from uv.lock and the Linux payload. Native execution
extracts to a fresh per-run directory in local app data and removes only
that runtime on exit. Account for the **64 MiB** signed download cap,
memory held by the Workspace, transfer costs and local extraction space
before approving any rollout. No new paid resources are assumed.

- Run `uv run pytest -q lab/test_desktop.py lab/test_cloud_workspace.py`.
  The desktop lifecycle tests use fake adapter and delivery boundaries.
  Windows runs the real DPAPI, directory ACL and SQLite checks.
- On Windows, `uv run python -m installer.check_windows` exercises the native
  Go launcher and bundled interpreter with a missing profile. No WSL or
  database is needed. No installer is published.
  It also opens the setup window in Korean and English, and checks that text
  fits at 100%, 150% and 200% scaling. CI keeps both review images for a week.
- On Linux run `uv run python -m installer.check_package`,
  `PG_MAJOR=17 bash lab/check-preflight.sh` and
  `bash lab/check-managed.sh workspace`. The last rehearsal uses a real
  TLS PostgreSQL container, an isolated managed-store fixture and private
  receiver with loopback endpoints. The desktop backend runs on Linux.
- Require a Windows 11 UI acceptance pass per location and engine before
  distribution. Include wrong CA, switched location, restricted observer,
  stop, resume, rejected token, two profiles, an interrupted window and
  dashboard freshness. Neither a cross-build nor a simulated adapter
  establishes end-to-end Windows, Docker Desktop or WSL compatibility.
