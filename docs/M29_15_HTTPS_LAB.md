# M29.15 · Desktop HTTPS rehearsal

**Synthetic only.** No hosted deployment, public DNS, personal installation,
signing, distribution or changes to an existing database. The public demo,
trial, timers and legacy production stay separate. See [ADR 0041](adr/0041-desktop-https-lab.md).

## Automated Linux rehearsal

Use a disposable Linux x64 runner with local Docker, OpenSSL, Python 3.12
and the locked dependencies. Keep TMPDIR outside Git on private storage.
Leave PG_MAJOR and PYTHONOPTIMIZE unset. The lab creates and removes its
temporary fixture, two PostgreSQL 18 containers and their anonymous volumes.
Use only where this lifecycle is approved.

```sh
uv sync --locked
bash lab/check-managed.sh workspace
bash lab/check-managed.sh desktop-ci
```

Run sequentially. The first exercises independent owners, viewers and
revocation. The second uses the same managed roles, separate TLS Receiver,
shop and an invitation-only Workspace. A process-local resolver routes
workspace.dip.test port 443 to 127.0.0.1 port 8445. The HTTPS authority,
certificate verification and desktop delivery code remain unchanged.
The CI download contains inert bytes. The release verifier and Windows
runtime have separate checks. Never install or distribute the fixture.

The test signs up an owner, signs out and back in, checks download access,
tests the observer without a token, registers the selected digest and
requires a fresh scoped receipt. A second profile uses the wrong Workspace
trust root. Expect a local delivery status of 503 and no receipt. Restart
with the correct trust, drain the queue and require a verified observation
within 65 seconds. The Workspace freshness limit stays at 45 seconds.
A successful stop must return zero. This exercises the Linux backend of
the WSL path. It does not test Windows rendering, DNS setup or DPAPI.

## Local Codex handoff for a later approved Windows 11 session

> Read AGENTS.md, this guide and M29_13_WINDOWS.md. Preserve other checkouts.
> Report blocked until the owner authorizes the disposable Windows lab,
> candidate execution, isolated hostname and certificate trust, Docker
> fixtures and their teardown. Never change personal DNS, trust or databases.
> Use a disposable Windows 11 x64 environment with Ubuntu 24.04 WSL2 and
> local Docker. Stage the locked tools and images before blocking external
> traffic. Keep the candidate, keys, credentials and screenshots out of Git.
> Do not send tokens, passwords, raw HTML or local paths in the report.

1. Verify the candidate was explicitly built for **workspace.dip.test**.
   From an approved clean Linux x64 checkout use
   `uv run python -m installer.build workspace.dip.test /protected/DIP-Setup.exe`.
   Use a fresh protected path. This unsigned lab binary requires explicit
   execution approval. Never substitute a real service or use a production
   signing key. The manual lab serves no downloadable binary.
2. In the disposable environment only, require an isolated mapping of the
   test hostname to 127.0.0.1 and verify Windows-to-WSL loopback forwarding.
   Check Windows and Ubuntu for port collisions including 443, 9443 and
   55433. Stop if 443 requires elevation or if isolation is uncertain.
   Do not open firewall ports or bind a wildcard. Use one combination at a time.
3. From Ubuntu run `bash lab/check-managed.sh desktop-gui --disposable-lab`
   in an interactive terminal. The listener checks its HTTPS landing before
   revealing the fixture directory. Keep the terminal open. No system trust
   or name settings are changed by the script. Confirm the generated
   desktop.crt fingerprint independently before trusting it only inside
   the disposable client. Never copy a private key. Stop on browser warnings.
4. Visit https://workspace.dip.test/ and use the private invitation file
   locally for a synthetic owner. The operator supplies the approved binary
   separately. Select Docker Desktop, PostgreSQL, localhost port **55433**,
   database **shop**, the public pc/shop/server.crt copied to a local
   Windows path, and the observer password from pc/password. Check the
   displayed host and run Test connection. The existing synthetic fixture
   uses 55433 instead of the previously suggested 15432.
5. Use Connect a database → Advanced to register the lab alias only after
   the test. This exercises the existing token path without publishing an
   unsigned installer. Approve the first sample and check the receipt.
   Follow the Windows matrix for stop, restart and failure cases. Record
   signed download acceptance separately as blocked pending release approval.
6. Stop monitoring first. Enter in the lab terminal ends the rehearsal and
   triggers temporary fixture teardown. Preserve only approved redacted
   results. Dispose of the isolated client under the approved lab plan.
   If interrupted, review only the lab's own resources before any cleanup.

## Launch decision

Retain the [M29.14 release and budget gates](M29_14_PRIVATE_BETA.md).
Review all-project billing, taxes, non-Railway services, signing, backups,
transfer and additional private resource usage. Count shared costs once.
Unknown inputs or a projection at $13 block review. Stop review begins at
$15. Require independent proof of trial shutdown and Windows acceptance.
No local pass establishes live routing, storage capacity or launch approval.
