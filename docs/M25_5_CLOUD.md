# M25.5 · Private workspace rehearsal

This change prepares an invitation-only staging service. No workspace URL
has been issued. Merging the code cannot create the service. The public
demo has no private signup or personal ingestion route.

## What runs on the PC

Use Linux or WSL2 with a local Linux Docker engine, uv, the OS CA bundle
at `/etc/ssl/certs/ca-certificates.crt` and the [M25 tools](M25_WORKSPACE.md).
Stop any M25 local shop first. Both labs use loopback port 55433.
The synthetic shop is a standalone PostgreSQL 18 container. It persists
under Docker. The private directory `~/.dip-shop` holds credentials and
agent state. No telemetry database or web server is installed by this mode.

After a separately approved rollout, get the verified HTTPS origin and
single-use owner code privately from the operator. Open the signup page
there, choose a unique username and a new password of at least 15 characters.
Owner codes and viewer invitations expire after 24 hours.

1. In the checkout run `uv sync --locked` and `./dip-shop start`.
2. Register the alias **shop** on the signed-in dashboard. Keep the token
   display open. Verify the hostname against the operator's address.
3. Run the displayed `./dip-shop connect https://HOST` command with the
   actual origin. Paste the installation token at the hidden prompt only.
   Never paste a DB password, owner code or invite there. The command installs
   a private M24 profile, checks TLS and transmits one sample.
4. Select **Check first sample**. Expect **Recent**. Start ongoing 15-second
   sampling with `./dip-shop run`. It waits for the next sample window.
   Refresh the dashboard to see new readings. Run `./dip-shop order` in a
   second terminal for one synthetic purchase. Check `./dip-shop status`
   and **Sample history** after two windows.
5. Stop the agent with Ctrl+C before `./dip-shop stop`. Resume with
   `start` and `run`. Stopping preserves files and containers. For rotation
   stop the agent first, rotate in the dashboard, then append a fresh profile
   name to both the connect and run commands. Revocation rejects the old token.
   The agent copies the CA bundle at install time. Renew the profile after
   trust changes. The local shop certificate lasts 90 days.

The PC needs outbound HTTPS. Never expose its database port. Use synthetic
data only. Avoid shell tracing and terminal recordings. The public hostname
is operator supplied and must be checked independently before sending a token.

## Operator gates before any rollout

- Obtain approval for costs, infrastructure, schema changes and deployment.
  Confirm the bounded week has actually ended. Review the full monthly
  projection against the $15 ceiling, including the existing production
  and demo services. Do not assume a free additional project or domain.
- Use an **empty dedicated** managed tenancy store. Preserve the populated
  trial store. The existing managed bootstrap and t007 migration in
  [the staging guide](M23_SUPABASE_KO.md) establish role isolation.
  After reviewing grants, use psql as migrator on that empty store with
  `managed_workspace=1` and `bootstrap` set to the lowercase SHA-256 hex
  digest of a private 32-byte random unpadded base64url code (hash the
  43 ASCII characters without a newline). Apply `deploy/personal.sql` once.
  Keep the clear code out of SQL, arguments, CI and logs. No automatic
  renewal, password reset, pruning or migration of existing data is included.
- Use a separate private staging network. Its dedicated dip-receiver on
  port 9443 must use the same fresh store with only its receiver login.
  Use a distinct private CA for that receiver. Verify both roles before
  opening traffic. Do not route this network to the demo gateway.
- Build `Dockerfile.workspace` for the private dip-workspace service in
  staging. Use a nonprivileged PORT, DIP_CLOUD=1, DIP_WORKSPACE_HOST
  (bare public DNS name), DIP_WORKSPACE_CERT_PEM and DIP_WORKSPACE_KEY_PEM
  for the private TLS listener, DIP_RECEIVER_CA_PEM for the receiver,
  and DIP_STORE_PROFILE, DIP_SUPABASE_REF, STORE_HOST, DIP_CA_PEM and
  WORKSPACE_PASSWORD for verified managed storage. No other DB login,
  provider token or public Railway domain belongs here.
- Use a dedicated HTTPS-only Cloudflare Tunnel hostname with verified
  private origin TLS, preserved public Host and a single edge-set
  X-Forwarded-Proto of https. Reject HTTP at the edge. Disable caching,
  request body and credential logging. Rate-limit authentication and
  ingestion. Preserve cookies, Origin and agent Authorization. Confirm
  these contracts in a separate live review before onboarding anyone.
- Smoke test a synthetic owner, viewer, one sample, history and revocation.
  On failure stop onboarding and isolate the new route under the approved
  change plan. Preserve the store and evidence. This change supplies no
  deployment or rollback automation.

## Offline verification

Run `uv run pytest -q lab/test_cloud_workspace.py` and
`bash lab/check-managed.sh workspace` from the synced checkout. The second
command uses ephemeral Docker resources and local TLS ports 8445 and 9443
plus the shop port. It emulates the tunnel header and private DNS. It uses a
local PostgreSQL role fixture, the actual workspace handlers, receiver
and M24 agent. It cannot validate provider routing, billing or pooler behavior.
