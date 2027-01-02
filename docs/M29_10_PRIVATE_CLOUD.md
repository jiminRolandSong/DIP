# M29.10 · Private cloud beta

For the current wizard follow [M29.11 desktop setup](M29_11_DESKTOP.md). The first connection steps below document the earlier WSL-only build.

**Implementation and isolated rehearsal only.** No private URL, released
installer or public signup is available. [ADR 0038](adr/0038-private-cloud-first.md)
sets the product direction. The [public demo](../README.md) stays synthetic.

## First connection after rollout

1. Use the HTTPS address and owner code received privately from the operator.
   Open `/signup`, create a unique account and sign in. Only owners can
   register databases or download the installer. A viewer invitation grants
   read access to the existing workspace.
2. Register a non-sensitive alias. Keep the enrollment page open. Verify
   the address against the independent invitation before copying the token.
3. On Windows x64 download **DIP-Setup.exe** from the enrollment page.
   Verify the expected publisher and checksum before opening it as a regular
   user. The first build requires an existing WSL2 distribution named
   Ubuntu running Ubuntu 24.04 x64 with Python 3.12, system CAs, a private
   Linux home on encrypted storage and a non-root default user. It bundles
   the Agent and locked Python dependencies. No local web server, Docker,
   Git checkout, uv installation or administrator access is required.
4. Use only an isolated synthetic PostgreSQL 16 or 18 server reachable on
   **localhost inside Ubuntu**. Prepare a [dedicated observer](M24_LOCAL_PREFLIGHT.md)
   and a server certificate valid for localhost. Confirm the exact instance
   and port. Windows and WSL can each have their own server on 5432.
   The wizard does not discover ownership, create roles, issue certificates,
   modify grants or enable Windows database access.
5. Enter a fresh local profile name, port, database, absolute Ubuntu path to
   the public database CA, observer password and installation token. Use
   **Install and send first sample** and verify the destination in the
   confirmation dialog. Input goes by pipe to the local helper. It installs
   a private profile, verifies permissions and TLS, then attempts one
   heartbeat and sample. Clear sensitive clipboard entries.
6. Choose **Check first sample** in the browser. Only **Sample verified**
   confirms a fresh matching observation and healthy heartbeat. A one-shot
   sample goes stale after 45 seconds. If setup retained a profile, check
   delivery before retrying. A new installation requires a fresh profile.
7. For ongoing monitoring select **Start installed profile** with the
   installed name in the same installer. Confirm explicitly. Keep the
   console open and stop with Ctrl+C. Closing the setup window alone does
   not stop a separate console. No service, login task or auto-update is
   installed. The dashboard's **Open live dashboard** reloads a read-only
   view every 15 seconds. Stop live view to return to manual refresh.
   A reload cannot start collection. Verify new timestamps after each start.

The installer extracts a version-specific directory under `~/.dip-agent-*`.
Profiles, local passwords, CAs, tokens and queues remain in
`~/.dip-cloud/agent-PROFILE`. Protect both locations. Signing an installer
does not protect a compromised local account. Stop before rotating a token.
Rotation invalidates the old token immediately. Use a new profile and never
copy the old queue. Revoke access in the Workspace for permanent disconnect.

## Terminal alternative

Use a trusted checkout on Linux or WSL2. Replace HOST with the verified
public DNS hostname. Keep secrets out of commands and shell history.

```bash
uv sync --locked
./dip-cloud discover
./dip-cloud connect https://HOST lab1
```

Discovery reads bounded socket metadata. Confirm the hostname independently,
then enter target details. CHECK installs and probes. SEND authorizes the
first cycle. Declining SEND leaves the profile installed. Use
`./dip-cloud verify lab1` for a probe without upload, `sample lab1` for
one cycle including any due retries, `run lab1` for foreground collection
and `status lab1` for local queue and health. The same launcher supports
`pause lab1` and `resume lab1` on a stopped profile. Neither revokes a token.
The [Docker shop](M25_5_CLOUD.md) remains available for lab operators.

## Private service and release gates

- Reuse the [M25.5 deployment prerequisites](M25_5_CLOUD.md#operator-gates-before-any-rollout)
  for the empty dedicated store, owner bootstrap, restricted roles, receiver,
  Railway private network and HTTPS-only Cloudflare Tunnel. The public Worker
  has no access. Confirm trial completion and obtain separate approval before
  any hosted changes. Do not run bootstrap against the trial store.
- Keep authentication, enrollment, download and ingestion rate limits at
  the private edge. Disable caching and sensitive logging. An open live
  tab makes at most four scheduled page refreshes per minute plus stylesheet
  requests under normal browser behavior. Each refresh reads session,
  inventory and alerts without per-installation queries. A continuously
  running profile targets 5,760 samples and 5,760 heartbeats per day before
  retries. Review storage growth, installer transfer, process memory, DB
  connections, network and all monthly services against the total $15 cap.
  No live cost or capacity is established here.
- For a local candidate on Linux x64 with Python 3.12, uv and Go 1.26,
  run `uv run python -m installer.build workspace.example.org /tmp/DIP-Setup.exe`
  from a clean checkout. Replace the example host for a real build. The
  output is **unsigned** and stays outside Git. Audit dependencies,
  [licenses](THIRD_PARTY.md) and contents. Run a Windows 11 + WSL2 acceptance test with a synthetic
  target, including cancel, wrong CA, duplicate profile, rotation, foreground
  start and stop, reboot and no automatic restart. Require Authenticode
  signing and trusted publisher verification before distribution.
- After Authenticode signing, sign the ASCII message
  `DIP-Setup-v1\nHOST\nSHA256\n` with a dedicated offline Ed25519 release
  key. Use actual LF bytes including the last one, the exact bare host and
  lowercase hex digest of the final executable. Mount the executable and
  raw 64-byte `DIP-Setup.sig` read-only under `/run/dip-release/`. Pin the
  32-byte public key as lowercase hex in `DIP_SETUP_PUBLIC_KEY`. The server
  verifies this detached signature at startup, not the Authenticode chain.
  It retains the verified bytes in memory (64 MiB limit from M29.11). An absent key
  disables downloads. Invalid configured releases fail startup. The owner
  download path is `/download/DIP-Setup.exe`. Keep signing keys offline.
- Check owner, viewer, unrelated tenant, stale data, first receipt and
  revocation on the isolated private host before inviting users. Follow
  [M29](M29_BRIEFING.md) for evidence review. External AI remains off by
  default and needs explicit owner consent per request.
- For rollback, stop new enrollment and isolate the private route, restore
  the previous reviewed image and matching signed release or disable the
  download key. Preserve the store and profiles. Review token revocation
  separately. Existing Agents keep their local queues and retry policy.

## Validation

Run `uv run pytest -q lab/test_cloud_workspace.py tests/test_tenants.py`,
`bash lab/check-managed.sh workspace` and `uv run python -m installer.check_package`.
The Docker rehearsal substitutes loopback DNS and trust for the public edge.
It covers two owners, a viewer, actual TLS delivery from a shop, standalone
terminal and wizard backend, health, sessions, replay, weekly report and
revocation. The package check exercises extraction, rejected input and the
bundled launchers. Cross-compilation does not test Windows UI, WSL process
transport, publisher trust, external providers or public network routing.
