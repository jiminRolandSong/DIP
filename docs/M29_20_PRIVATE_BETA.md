# M29.20.1 to M29.20.5 · Private beta rollout record

State on January 3, 2027 (KST), written for independent review. The service at
https://app.dipcloud.dev is online, empty and closed to signup. Provider
identifiers stay outside Git.

## Release

- Base: main `0f6d8bd`. Change: [PR 84](https://github.com/jiminRolandSong/DIP/pull/84).
- Deployed: snapshot `ce67f15` on all three services. It equals reviewed commit
  `57028f5` without the root railway.toml. See [deployment](PRIVATE_DEPLOYMENT.md).
  Later commits on the branch change only the tunnel route file, its test and
  documentation, and restore railway.toml.
- Receiver and Workspace runtime code is unchanged from main. New code is the
  connector, the operator console and the invitation SQL ([ADR 0046](adr/0046-private-connector.md)).

| Service | Image | Listener | Public domain or TCP proxy |
| --- | --- | --- | --- |
| dip-receiver | Dockerfile.receiver | 9443, private HTTPS | none |
| dip-workspace | Dockerfile.workspace | 8443, private HTTPS | none |
| dip-tunnel | Dockerfile.tunnel, cloudflared 2026.12.2 | none, outbound only | none |

Independent Railway project, staging environment, Singapore, one replica each.
Commits are pinned. Two later pushes to the branch started no deployment.

## Update, January 3, 2027, 02:23 KST

All three services were redeployed from snapshot `e0bd559`, main `094a72c`
without the root railway.toml. This adds the PostgreSQL setup SQL from
[ADR 0048](adr/0048-ordinary-databases.md) to the Workspace. There was no
migration. Every service started with its sealed values, and the public checks
below passed again. The setup SQL needs a signed-in owner. It was
checked in a local image of the same snapshot, not on the live site. Roll back by pinning `ce67f15`.

## Verified on the live service

| Check | Result |
| --- | --- |
| Supabase roles | receiver and workspace can log in. migrator and dip_maintenance cannot. No elevated attributes, memberships or direct table grants |
| Functions | receiver executes only remote_push, maintenance only prune, workspace 17 reviewed functions |
| Supabase API roles | anon, authenticated and service_role have no access to the tenancy schema |
| Store TLS | both services start with sslmode verify-full and the pinned CA through the session pooler |
| Tunnel | healthy, four connections, origin verification on |
| Workspace to receiver | a well-formed heartbeat with a forged token returns 401 |
| Anonymous requests | pages, API and installer 401. Agent endpoints 401 without a token |
| Login and signup | unknown user and invalid invitation 401, wrong or missing Origin 403 |
| Spoofed X-Forwarded-Host | 403 |
| Plain HTTP | 403 at the edge, no redirect |
| Cache | private, no-store and cf-cache-status DYNAMIC |
| Rate limit | 429 after about 20 requests in 10 seconds from one address |
| Browser | home, login and signup at 1440 px and iPhone 13 size: 200, no horizontal overflow, no console errors |
| Store contents | no account, organization or installation |

Two faults were found and fixed during rollout. Railway built the operator
image because of the root railway.toml. That container refused to start. The
tunnel then added X-Forwarded-Host because of httpHostHeader, so the Workspace
answered 403 to everything. The check was kept and the tunnel setting removed.

## Verified with synthetic data only

Signup, login, logout, tenant isolation, token registration and revocation ran
against the real images and a disposable PostgreSQL in
`bash lab/check-managed.sh private`, locally and in CI. Backup and isolated
restore passed on a synthetic PostgreSQL 17 store. None of these ran on the
live store, because signup is closed.

## Live backup

The owner ran `deploy.private_backup create` on a Windows PC on January 3, 2027,
02:48 KST (commit `3a5e413`). The console reported the restored copy identical:
13 tables, 29 functions, and only the schema version and the placeholder
invitation as rows. One encrypted file exists on that PC. This proves the
procedure and the schema, not the recovery of real user data. Repeat it after
the first signup.

## Not verified

- Live signup, live tenant isolation and a real Agent delivery.
- The public certificate chain and TLS 1.0/1.1 refusal from an ordinary network.
  The test host sits behind a TLS-inspecting proxy.
- Cost over a full billing period, and behaviour after certificate renewal.

## Cost

| Item | USD a month, before tax |
| --- | --- |
| Railway projection before this project | 12.07 |
| Three new services, first minutes | about 3.4 to 3.8 |
| Domain, assumed | about 1 |
| Total | about 16.5 to 17 |

The services measured 120, 136 and 79 MB and about 0.02 vCPU together under
test traffic. Review starts at 18 and 20 is the ceiling. Tax could move the
total past 18. Measure again after a day. A Railway hard limit would also stop
the production service, so none was set.

## Rollback

1. Delete the app DNS record. The site disappears and no data changes.
2. Remove the dip-tunnel deployment. Nothing else can reach the Workspace.
3. Run `deploy.private_setup lock` to disable all database logins.
4. For a bad release, pin the previous snapshot or roll back in Railway. The
   previous release is `ce67f15`.

Do not delete the store. Keep the release branch while services pin its commit.

## Open problems

- The free store pauses after about a week without activity and holds 500 MB.
- Listener certificates expire after 365 days without automatic renewal.
- The single free rate-limit rule covers these paths on every host in the zone.
- The in-app login limit is shared by all visitors, 20 attempts a minute.
- Five secrets are sealed, checked by name only: RECEIVER_PASSWORD,
  DIP_RECEIVER_KEY_PEM, WORKSPACE_PASSWORD, DIP_WORKSPACE_KEY_PEM and TUNNEL_TOKEN.
- The console was used once, before its failure handling and target checks were
  strengthened in review. The new version has run against the lab store and a
  simulated CLI, not yet against the real Railway CLI.

## M29.20.6 readiness

Infrastructure is ready and the live backup was restored in isolation. Before
the first signup, issue one owner code with `deploy.private_setup invite`. The placeholder code is unusable and
expires on January 4, 2027, 01:06 KST.

Before M30: first signup, two-tenant isolation on the live store, Windows 11
acceptance, installer signing, a synthetic Agent delivery, a one-day cost
measurement, a backup routine and a certificate renewal rehearsal.
