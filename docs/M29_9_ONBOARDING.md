# M29.9 · First private PostgreSQL connection

Use a disposable synthetic database on Linux or WSL2. Nothing here enrolls a
PC in the public demo. No personal service has been provisioned. Start with
the included shop if you are unsure what is running on your computer.

## Find candidates without connecting

From a trusted checkout, run `uv sync --locked` then `./dip-workspace discover`.
The command examines at most 4,096 directory entries each in
`/run/postgresql` and `/tmp`. It recognizes local PostgreSQL socket names
and prints only candidate port numbers. It does not enumerate databases,
connect to servers, check TCP listeners, inspect Docker or send telemetry.
A socket can be stale or misleading. WSL2 may not see Windows PostgreSQL.
An empty list does not rule out a running server.

## Create a private workspace

1. Check the [M25 requirements](M25_WORKSPACE.md). With free ports 8444,
   55432 and 55433, start `./dip-workspace start` in terminal A. This
   creates a separate Docker store **and** sample shop on first launch.
2. Verify the fingerprint locally. Visit `https://localhost:8444/signup`,
   redeem the owner code and choose a unique username and password.
   Sign in at `https://localhost:8444/` after signing out. Workspace settings
   supports renaming and invitation management. Viewers cannot enroll agents.
3. Choose **Register a database**. Enter a non-sensitive alias such as
   `shop`. Keep the one-time token display private. Choose one path below.

### Included shop

Run `./dip-workspace connect` in terminal B and enter the installation token
at the hidden prompt. This installs the default shop profile, checks its
permissions and sends one sample. Use `./dip-workspace run` for continuous
collection. You can omit the profile name for this default installation.

### Separate synthetic PostgreSQL instance

Verify your target independently. Prepare the [dedicated observer](M24_LOCAL_PREFLIGHT.md)
on an isolated PostgreSQL 16 or 18 fixture. The server must accept TLS on
localhost and its certificate must cover localhost. Never loosen shared
grants, use an administrator login or disable certificate verification.

1. Run `./dip-workspace attach lab1` in terminal B. Choose a fresh local
   profile name. It is independent of the workspace alias.
2. Enter the verified port, database name and absolute public CA path.
   The wizard pins the receiver to the local Workspace. Confirm with
   `CHECK` to install and probe. Enter the observer password and the
   installation token only at their respective hidden prompts.
3. Inspect the returned capabilities. The probe verifies receiver TLS,
   not token acceptance. Restricted visibility stays explicit. Only
   `SEND` submits the first heartbeat and sample with optional health
   and session observations. Declining leaves the private profile installed.
4. If checks failed, inspect grants and certificates before trying again.
   Existing profiles are never overwritten. Use a fresh name after rotating
   the installation token. Temporary input files use mode 0600 in a private
   directory. The installed Agent retains its private copies. Protect the
   entire workspace home on an encrypted local filesystem.

## Confirm and recover

Choose **Check first sample** on the token screen or **Check connection**
on the database card. The owner sees the current installation's receipt.
A recent heartbeat alone cannot produce **Sample verified**. The latest
usable slot must match the receiver's fresh slot. Heartbeat and sample
must both be at most 45 seconds old with no reported delivery trouble.
After one-shot collection the page naturally becomes stale.

| Local command | Effect |
| --- | --- |
| `./dip-workspace verify lab1` | Probe observer and TLS. No upload. |
| `./dip-workspace sample lab1` | Probe, then submit one cycle. This can also drain due packets. Wait for a new 15-second window. |
| `./dip-workspace run lab1` | Run in the foreground. Stop with Ctrl+C. |
| `./dip-workspace status lab1` | Inspect local health, queue, drops and disk accounting. |
| `./dip-workspace pause lab1` | Disable a stopped profile without deleting data. |
| `./dip-workspace resume lab1` | Enable it again. Verify and run explicitly. |

Pause does not revoke server access. For lost credentials, stop the process,
rotate through **Manage token** and create a fresh profile. Revocation is
permanent. Use a new registration to reconnect after revocation. Never copy
a queue across installations.

## Validation

Run `.venv/bin/pytest -q tests/test_tenants.py lab/trial/test_agent_release.py`
and `.venv/bin/python -m lab.check_personal`. The second command uses new
disposable containers and a temporary home. It exercises invitations, login,
viewer restrictions, a second owner, registration, receipt, restart, pause,
resume, rotation and revocation. It supplies synthetic wizard inputs directly.
The [separate hosted rehearsal](M25_5_CLOUD.md) remains approval-gated.
