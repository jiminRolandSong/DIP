# M29.13 · Windows onboarding validation

**Hold private enrollment.** Baseline bde88b1 includes #72. No live checks,
new automation, hosted changes, signing or distribution in this milestone.

## M29.16 · First owner acceptance

In Windows and Docker Desktop modes choose **Browse** to select a public
PEM certificate on a local fixed disk. A path may also be entered by hand.
Cancel must preserve existing fields. WSL2 requires an absolute path inside
Ubuntu and disables Browse. Never supply a private key.

Confirm that the token and Install and connect controls are disabled until
Test connection passes. A successful test moves focus to the token field.
Register once on the owner download page. Keep the resulting one-time token
page open until submission. Changing the target must clear and lock the
token. Starting an existing profile must remain available without entering
new credentials. Repeat at 125% and 150% scaling, using Tab and Shift+Tab.

Run the same focused suite in Ubuntu and on Windows from a reviewed checkout.

```sh
uv run pytest -q -rs lab/test_desktop.py lab/test_cloud_workspace.py tests/test_tenants.py tests/test_performance.py
```

Windows CI also runs `uv run python -m installer.check_windows`. The
Workspace fixture generates a temporary test CA in memory. Leave machine
trust and SSL_CERT_FILE unchanged. Invalid origins and mismatched
confirmations must leave no profile directory. POSIX ownership and Unix
socket tests still run on Linux. The optional model test needs its own lab.
Use [the HTTPS rehearsal](M29_15_HTTPS_LAB.md) for first receipt and recovery.
CI cannot establish actual picker behavior or signed Windows acceptance.

## Journey audit and scope

1. The private landing, invitation signup and login use existing Workspace
   accounts. The operator must provision an isolated store and issue the
   first owner invitation. Open signup and self-service team provisioning
   are outside this rehearsal. Test an owner, a viewer and another tenant.
2. Use the owner download guide. A missing signed file blocks download.
   Windows includes a runtime. Ubuntu 24.04 on WSL2 requires the existing
   distribution and Python bootstrap. No full local DIP service is needed.
3. Select location and engine explicitly. Check port reads one exact IPv4
   loopback listener locally. It cannot identify the process, distinguish
   Docker from Windows or prove TLS. Do not scan other ports or networks.
4. Follow [desktop prerequisites](M29_11_DESKTOP.md). A DBA reviews
   [PostgreSQL grants](../deploy/observer.sql) including inherited TEMP and
   CREATE, read-only defaults and the connection limit. For MySQL 8.4 use
   REQUIRE SSL and only the observer column grants for statement summaries,
   global status and digest statistics in [the fixture](../lab/mysql-init.sh).
   Never run the fixture against a user DB or copy runner privileges.
   Check CA format and path first, then localhost certificate identity,
   port, observer authentication and permissions. Never disable verification.
5. Test locally without a token. Changing profile, port, database, CA path,
   password, location or engine requires another test. The confirmation
   names the engine and port. Connect independently probes again. The GUI
   gate tracks edits, not replacement of a service behind an unchanged port.
6. Register once. Confirm one submission and use Check first sample.
   Require a matching revision, fresh heartbeat and matching observation
   within 45 seconds. Delayed history alone cannot pass. Monitoring is off.
7. Start monitoring uses the saved profile. Stop keeps it. A failed initial
   delivery can leave a saved profile. Inspect receipt and network, then
   resume that profile. Never reuse a queue across token rotation. Revocation
   blocks future ingestion. No startup task or automatic update is enabled.

## Release gate

8. Follow [build and detached verification](M29_12_BETA.md). Review the
   embedded origin and both runtimes before seeking signing approval.
   After authorized signing, independently obtain the final executable
   SHA-256 and the publisher leaf certificate SHA-256 from release control.
   In PowerShell 7 on Windows use a protected local directory and run

   ```powershell
   ./installer/verify_windows.ps1 -Path $absoluteExe -FileSha256 $releaseHash -CertificateSha256 $publisherPin
   ```

   Require success immediately before use. Windows trust checks can contact
   certificate services. Reject missing pins, untrusted publishers and
   changed bytes. Review certificate renewal separately. The script does
   not run the installer. Require the existing host-bound Ed25519 check too.

9. **Local Codex prompt for Windows 11**

   > Read AGENTS.md and docs/M29_13_WINDOWS.md on the reviewed commit.
   > Report prerequisites only until the owner approves PC testing.
   > Never use personal databases, demo services or real secrets. After
   > approval use a disposable Windows 11 x64 lab and isolated synthetic
   > Workspace. Run uv sync --locked, uv run pytest -q lab/test_desktop.py
   > and uv run python -m installer.check_windows. Use only an approved
   > candidate. For each Windows, Ubuntu WSL2 and Docker Desktop location
   > test PostgreSQL and MySQL 8.4. Record pass, fail or blocked per case.
   > Check keyboard and 125/150 percent scaling, wrong port, invalid CA,
   > wrong hostname and excess grants. Confirm no send before consent.
   > Edit inputs after a successful test and verify the token clears.
   > Verify first receipt, a second profile, Stop, manual restart, closed
   > window and no automatic startup. Simulate receiver loss inside the lab
   > only, restore, verify fresh delivery and check revoked-token rejection.
   > Report versions, commit, timings and redacted outcomes only. No uploads,
   > signing, deployment, cleanup of records or system configuration changes.

10. Reuse the Railway service definitions, Supabase schema, dedicated
    Cloudflare tunnel pattern and aggregate Grafana metrics only after
    capacity review. Require separate private credentials, network, store,
    hostname and cache policy. Do not share demo routes or production data.
    [Historical sizing](experiments/M23_5_STORAGE.md) at 18.22 MB/day
    implies about 127.54 MB per week for one synthetic stream before
    additional private features. Measure private growth separately.
    The [offline example](M29_12_BETA.md) totals $12/month and 195 MB
    for one week. It is fictional and blocked. Require actual all-project
    bills, signing, backups, transfer and quotas. Hold at $13 and request
    stop review at $15. Require independent evidence of prior trial shutdown.

11. Before admitting a user require green CI, Windows matrix evidence,
    owner-only downloads, cross-tenant denial, public/private separation,
    restore and rollback rehearsal, measured cost and explicit owner approval.
    Run the [beta checks](M29_12_BETA.md) plus
    `uv run pytest -q tests/test_performance.py lab/test_desktop.py`.
    Synthetic CI cannot establish DNS isolation or actual PC compatibility.
