# M25 · Try the workspace on one PC

See [guided onboarding](M29_9_ONBOARDING.md) for optional local PostgreSQL selection and a per-installation receipt.

Use a trusted Linux machine or WSL2 with a local Linux Docker engine,
Bash, GNU coreutils and tar, flock, OpenSSL and uv. Keep the checkout
and home directory on the Linux filesystem. The lab needs free loopback
ports 8444, 55432 and 55433. Use a clean terminal without provider, PG
or database password variables. The first run may pull postgres:18-bookworm.
Only use synthetic data. No external account or second participant is required.

## First owner

From the repository root in terminal A, run

```bash
uv sync --locked
./dip-workspace start
```

Keep A open. Visit **https://localhost:8444/signup** on this PC.
The certificate is local and self-signed. Compare its SHA-256 fingerprint
with terminal A before accepting a site-specific exception. Stop on mismatch.
Do not disable verification globally, forward ports or expose the site.

Paste the private owner code from A. Choose a unique username of 3–32
letters, digits or underscores and a new password of 15–128 characters.
Keep your password safe. There is no reset flow. The code works once for
24 hours. Restart before first signup to replace an expired code.
After signup use **https://localhost:8444/**. Sessions last 30 minutes.
Workspace settings let the owner rename the workspace.

## First sample

1. Register the alias **shop**. Leave the one-time token display open.
2. In terminal B in the same checkout, run `./dip-workspace connect`.
   Paste the installation token at the hidden prompt. Avoid command arguments,
   screenshots, chat and shell history. The CLI installs a private local
   profile, checks both TLS peers and sends one sample.
3. Choose **Check first sample**. Expect **Recent** and a UTC timestamp.
   Use **Refresh** to update the page. A sample becomes stale after 45 seconds.
4. For continuous sampling run `./dip-workspace run` in B. The agent waits for the next 15-second window to avoid duplicate delivery. In a third terminal
   `./dip-workspace order` performs one synthetic checkout. After two 15-second
   windows refresh **Sample history**. Inspect `./dip-workspace status` as needed.
   The observer sees transaction totals. Query attribution can be unavailable
   with this restricted role. There is no automatic workload.

Stop the old agent before rotating a token. Use `./dip-workspace connect shop2`
for a fresh profile and then `./dip-workspace run shop2` or
`./dip-workspace status shop2`. Each profile points to the same sample shop.
Rotation immediately invalidates the previous token. Revocation is permanent.

## Try access controls alone

Choose **Invite viewer**. Open the signup page in a private window on the
same PC, use the invitation code and a different username. Check that the
viewer sees the samples and no management controls. Disable the viewer in
the owner window and refresh the private window. Access should end immediately.
Disabled handles remain reserved. Invitations expire after 24 hours, work
once and can be cancelled. Up to ten can be pending. No email is sent.

## Stop and resume

Press Ctrl+C in B and A, then run `./dip-workspace stop`. Docker containers,
volumes and the private directory `~/.dip-personal` persist. Resume with
`./dip-workspace start` and `./dip-workspace run`. Keep this directory private.
It contains keys, credentials, local agent state and the bootstrap code.
There is no scheduled cleanup, retention, certificate renewal or automatic
update. Certificates last 90 days. Use short sessions and monitor disk space.

For an interrupted initial setup, resolve the port or Docker issue and use
a fresh absolute `DIP_PERSONAL_HOME` outside the checkout in all terminals.
Preserve the previous files and containers. This preview has no in-place
upgrade path. Never apply its SQL to existing stores. Hosted signups, public
delivery of invitations and production database onboarding remain separate.
