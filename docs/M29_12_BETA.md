# M29.12 · Private beta readiness

**Hold for owner review.** This is an isolated rehearsal. No signed download,
private domain, personal connection or hosted signup is announced. The
[public demo](https://dip-ingress.dip-staging-741e6515.workers.dev/) remains
synthetic. Never enter a code, token or database password there.

## First visit after an approved rollout

1. Verify the private HTTPS origin independently. Open its home page and
   join with a single-use code or sign in. A viewer reads the team's data.
   Only owners see registration, downloads, membership and token controls.
2. Choose **Download Agent**. If unavailable, wait for a reviewed release.
   Follow [desktop setup](M29_11_DESKTOP.md) to check the expected publisher,
   checksum, local observer, CA and database location. Use an isolated fixture.
3. **Check port** reads the selected runtime's IPv4 listener table locally.
   It matches only the entered port bound to 127.0.0.1. Windows and Docker
   use GetTcpTable. Ubuntu uses /proc/net/tcp. No connections, Docker access,
   profile inputs or telemetry are needed. Normal runtime extraction still
   applies. Wildcard and IPv6 listeners are excluded. Verify Docker publishing
   and instance identity yourself. **Test connection** checks the actual DB
   over TLS. A matching listener alone cannot establish identity.
4. Register a safe alias once and enter its token locally. Confirm **Install
   and connect**, then check the receipt. Only **Sample verified** counts
   toward fresh delivery. A recent historical slot may coexist with an
   unhealthy Agent. A missing stream counts as waiting. A changed revision,
   delayed receipt, stale heartbeat, queue or failed observation needs checking.
5. Start monitoring explicitly. Live view refreshes every 15 seconds while
   open. Closing that tab does not stop the Agent. Use **Stop monitoring**
   in the installer. Use the database card for history, query performance,
   weekly reporting and, on PostgreSQL, health and lock evidence. Follow
   [incident replay](M28_REPLAY.md) and [consented review](M29_BRIEFING.md).
   External review stays off unless separately configured and requested.

## Offline checks

Build from a reviewed checkout as described in [M29.10](M29_10_PRIVATE_CLOUD.md).
Both archived destinations must match the build host. Check the running
wizard address against the release record. After separate signing approval,
apply Authenticode first and independently verify the publisher. On Linux,
prepare the exact bytes for the offline Ed25519 signer, then verify with
the pinned public key in DIP_SETUP_PUBLIC_KEY and the raw DIP-Setup.sig
alongside the executable. Use an operator-controlled directory outside Git.

```sh
uv run python -m installer.release message workspace.example.org /path/to/release > /path/to/message.bin
uv run python -m installer.release verify workspace.example.org /path/to/release
```

Check exit status before signing. The verifier binds the supplied host to
the final file digest. It cannot attest the build process, inspect the
compiled host or check Authenticode. Never upload signing keys to the service.
No automatic updater is installed.

Run `uv run python -m deploy.beta < estimate.json` locally. These are
**fictional inputs** for a hold case, independent of the public trial.

```json
{
  "host": "workspace.example.org",
  "railway_cents": 900, "other_cents": 200, "additional_cents": 100,
  "used_bytes": 20000000, "quota_bytes": 500000000,
  "daily_bytes_per_agent": 25000000, "agents": 1, "days": 7,
  "trial_ended": false, "isolated": false, "windows_tested": false,
  "publisher_verified": false, "release_verified": false
}
```

Use monthly USD cents. Include all existing Railway projects once, all
other costs including store, edge, monitoring and signing, then incremental
private hosting including memory for the verified installer, traffic and
backups. Unknown costs must stay unresolved. Never substitute zero. Use the
private database baseline and a conservative measured daily growth rate
including indexes, alerts, bloat and headroom. Recalculate after one hour
and one day. A seven-day run expects 40,320 slots per Agent. The estimate
assumes no cleanup. It neither schedules retention nor enforces quotas.
Stop at the approved deadline. Preserve existing data. Review retention,
restore and deletion separately before any extension.

A missing input, failed attestation, duration outside 1–7 days, projected
$13 or storage at the lower of 350 MB and 70% blocks readiness. Escalate
for stop review at $15 or the lower of 400 MB and 80%. MB is decimal.
The storage count ignores CPU and network limits. Exit zero means ready
for manual review only. Confirm the trial actually finished and the
workload VM stopped. An estimated deadline is insufficient.

## Release and recovery order

1. Run `uv run pytest -q lab/test_cloud_workspace.py lab/test_desktop.py tests/test_tenants.py`,
   `bash lab/check-managed.sh workspace` and `uv run python -m installer.check_package`.
   Verify the Windows 11 GUI with disposable Windows, Ubuntu and Docker
   fixtures, including mismatched TLS, wrong port, stop and restart.
2. Require budget review and explicit owner approval before provisioning,
   signing, distribution, deployment or live data access. Follow the
   [private service contract](M25_5_CLOUD.md). Use a separate empty store,
   role set, private network, TLS Receiver, Workspace and dedicated tunnel
   hostname. Verify backups and restore in isolation. Leave the demo Worker,
   legacy production, public store and trial schedules untouched.
3. Bring up the private dependencies before exposing the new route. Confirm
   no shared caches, trusted Host and scheme, owner-only download, viewer
   denial, cross-tenant isolation and a fresh synthetic receipt. Verify the
   demo is unchanged. Admit the first owner only after acceptance.
4. On regression, freeze enrollment, stop the test Agent, isolate the new
   route if necessary and restore matching reviewed images and signed bytes.
   Disable downloads if trust is uncertain. Preserve queues and the store.
   Recheck isolation and receipt before reopening. Private service interruption
   is possible. Do not rotate tokens or delete records implicitly.
