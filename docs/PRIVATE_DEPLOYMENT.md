# Private staging deployment

The owner approved provisioning for M29.20.1 to M29.20.5 on January 3, 2027.
Signup, installer signing and personal database access stay closed. Use [ADR 0044](adr/0044-private-assignment.md),
[ADR 0046](adr/0046-private-connector.md), [the private contract](M25_5_CLOUD.md) and [the release review](M29_18_19.md).
The files under [deploy/private](../deploy/private) are offline inputs.
They do not create resources. The templates deliberately omit public
Railway domains, TCP proxies, cron jobs and installer release keys.

## Render the service settings

Run from the repository root with the locked environment. Use the fictional
example in CI. Keep real deployment inventories outside the repository.

```sh
uv run python -m deploy.private_plan < deploy/private/example.json
uv run pytest -q lab/test_private_setup.py lab/test_cloud_workspace.py tests/test_managed.py tests/test_tenants.py
docker build -f Dockerfile.receiver -t dip-receiver-check .
docker build -f Dockerfile.workspace -t dip-workspace-check .
docker build -f Dockerfile.tunnel -t dip-tunnel-check .
bash lab/check-managed.sh private
bash lab/check-managed.sh workspace
bash lab/check-managed.sh desktop-ci
```

Independently compare the private and excluded demo references with the
store selected for each service. Use the exact Seoul **session** pooler
hostname from the provider on 5432. Reject transaction pooling. The
renderer checks input consistency only. It cannot confirm project ownership
or live routing. Never give it a connection string, credential or PEM.

## Railway plan

Use a separate project and a dedicated environment named `staging`.
For each service use the repository root and pin the same release commit.
A pinned commit disables automatic source deploys. New Railway services cannot
select a config file, so set the Dockerfile, one replica, ON_FAILURE and three
retries from the indicated file directly. Railway still reads a root
railway.toml and lets it override those settings. It belongs to the operator
service and must stay on main. Pin a snapshot commit that differs from the
reviewed commit only by the removal of that file, and compare them with
`git diff REVIEWED SNAPSHOT`. A service that starts dip.main instead of its own
module was built from the operator file. It refuses to start without operator
credentials.
Use the image CMD, a single replica, private IPv6 DNS and no public port.

| Service | Reviewed settings | Private HTTPS authority | Login |
| --- | --- | --- | --- |
| dip-receiver | /deploy/private/receiver.railway.json | dip-receiver.railway.internal:9443 | receiver |
| dip-workspace | /deploy/private/workspace.railway.json | dip-workspace.railway.internal:8443 | workspace |

Verify Railway injects matching RAILWAY_SERVICE_NAME, RAILWAY_PRIVATE_DOMAIN
and RAILWAY_ENVIRONMENT_NAME. Apply only the corresponding settings block.
dip-tunnel uses Dockerfile.tunnel with the same restart policy and no login.
Set every sealed_inputs name with the operator console below, then seal the
values in the Railway dashboard and check the names only. Never put values in Git, CI, shell arguments,
chat, build logs or shared project variables. The two database passwords
must differ. No administrator, migrator, maintenance or provider tokens.
Use DIP_CA_PEM for the database trust chain. Each listener needs a separate
private key and certificate with its own internal DNS SAN. Only the
Workspace receives the receiver trust CA. Never pass a signing key.

## Operator console

Run on a trusted PC with the synced checkout and a current, signed-in Railway
CLI. Download the CA from the private Supabase project (Database, SSL). Create
the three services and apply their reviewed settings first. All identifiers
below are public. Secrets are prompted. The console detects the Seoul session
pooler and stores it as STORE_HOST.

```sh
uv run python -m deploy.private_setup audit --ref REF --demo-ref DEMO --project UUID
uv run python -m deploy.private_setup check --ref REF --demo-ref DEMO --project UUID --ca CA.crt
uv run python -m deploy.private_setup apply --ref REF --demo-ref DEMO --project UUID --ca CA.crt
```

Every action first verifies its target, before any prompt or change. Railway
must report the given project as `dip-private` with only its three services in
`staging`. Their settings must name the same private and excluded demo stores.
The public demo and the production project fail this check. The database must
then show the expected roles and owner, without the demo retention marker.

| Action | Effect |
| --- | --- |
| audit | Lists missing and unsealed names. Needs no database password |
| check | Adds the store state. Changes nothing |
| apply | First setup only. Refuses a deployment that already has credentials |
| rotate | Replaces both passwords and all certificates after a typed confirmation |
| invite | Prints one owner code. Reserved for the first signup |
| lock | Disables all four database logins |

`apply` and `rotate` publish every setting first and switch both database
logins last, in one transaction. Nothing is deployed. If publishing stops part
way, the logins are unchanged and running services continue. Do not redeploy
then, because the stored settings are mixed. Repeat the same command until it
finishes. After a completed `rotate`, redeploy all three services at once. New
database connections fail until that is done.

Seal the five values audit reports as unsealed in the Railway dashboard: open
the service, Variables, the menu beside the name, then Seal. The CLI cannot
seal an existing variable and sealing cannot be undone. Run audit again.
It reads the remaining values in memory to tell them apart and prints names only.

## Backup and restore check

The free Supabase plan has no automatic backups. Run this on the trusted PC
before the first signup, then before every change to the store. Docker must run.

```sh
uv run python -m deploy.private_backup create --ref REF --demo-ref DEMO --ca CA.crt
uv run python -m deploy.private_backup verify --file FILE.dipbackup
```

`create` only reads the store, from one read-only snapshot over verified TLS.
It writes one encrypted file (scrypt, AES-256-GCM) to `DIP-backups` in the home
folder, decrypts that file again and restores it into a temporary PostgreSQL 17
container without network. Row counts, content checksums, definitions, owners
and grants must match the source. The container is then deleted.

The passphrase is not stored anywhere. Without it the backup is lost. Keep it in
a password manager and a copy of the file off the PC. The file covers the
`tenancy` schema, not role passwords, Railway secrets or Supabase settings.
After a real restore run `rotate` for new logins and redeploy. `extract` writes
the unencrypted dump for pg_restore. Create the four roles first and delete
the dump afterwards.

## Pinned release and branch

All three services run snapshot `e0bd559` of branch
`claude/project-thread-hdvfpg`, main `094a72c` without the root railway.toml.
The previous release is `ce67f15`. Do not delete that branch, also after the pull
request is merged, and do not force-push it. A squash merge does not carry the
snapshot into main, so Railway could no longer build it again. Before removing
the branch, pin all three services to a newer snapshot on another kept branch
and verify them. Merging or pushing never deploys by itself.

To release again, create the snapshot on a kept branch, compare it with the
reviewed commit, change the pinned commit of each service and repeat the live
checks in the [rollout record](M29_20_PRIVATE_BETA.md).

## Edge plan

[tunnel.json](../deploy/private/tunnel.json) is the ingress section of a
dedicated cloudflared configuration. Run the connector inside the same
isolated private network. Include its resource usage in the budget.
Keep the tunnel credential exclusively on the connector. The launcher writes
the public Workspace CA to the indicated path. Apply the ingress section
unchanged as the remotely managed configuration of a dedicated tunnel. Do not
set httpHostHeader: cloudflared then adds X-Forwarded-Host and the Workspace
refuses every request with 403. Before exposing DNS, validate with
`cloudflared tunnel --config /secure/config.yml ingress validate` and
`cloudflared tunnel --config /secure/config.yml ingress rule https://app.dipcloud.dev/`.
Check that the apex and unrelated hosts hit the final 404 rule.

Configure edge controls separately. Reject plain HTTP, bypass cache,
suppress body and credential logging and rate-limit authentication and
Agent ingestion. Preserve Host, Origin, cookies and Agent Authorization.
Require exactly one trusted X-Forwarded-Proto with value https and no
Forwarded or X-Forwarded-Host. Never bypass origin TLS verification.
Block rollout if the plan cannot enforce these controls. No demo routes.

## Order and rollback

1. Confirm the trial has ended and preserve its final evidence. Check costs,
   backup and isolated restoration before opening service access. Start from
   the private t007 store with all four roles locked. Never rerun bootstrap.
2. Run the operator console. It applies the managed invitation overlay once
   with an unusable code, relocks migrator, leaves maintenance locked and
   enables only the two service roles. Issue the real owner code with `invite`
   immediately before the first signup. It expires in 24 hours.
3. Verify receiver TLS, role restrictions and unauthenticated rejection.
   Start Workspace, check private relay trust, then test the connector.
   Verify bad CA, wrong Host and cross-origin requests fail. Expose only
   app.dipcloud.dev after all gates pass. Verify no-store, owner invitation,
   viewer denial, cross-tenant denial, one synthetic sample and revocation.
   Keep Windows downloads closed until both release pins are approved.
4. On failure isolate only the new hostname, stop new enrollments, restore
   previous service images and matching sealed settings if available.
   For a first rollout stop the new services and relock their roles after
   draining sessions. Preserve evidence and the store. Never reverse the
   schema or change the public demo. Recheck isolation before reopening.

## Monthly cost

The ceiling is USD 20 for everything. Review at USD 18. On January 2, 2027
the Railway workspace projected USD 12.07 before tax for the period ending
January 20, including the plan fee. At the measured demo receiver usage of
92 MB and 0.005 vCPU, one such service costs about USD 1 a month at USD 10
per GB and USD 20 per vCPU. Workspace and connector usage are estimates until
measured after deployment. Count the annual domain renewal once, rounded up
to monthly cents. Supabase and Cloudflare stay on their free plans. A Railway
hard limit would also stop the production project, so use alerts instead.

The free Supabase plan has no automatic backups, a 500 MB quota, two active
projects and pauses an idle project after about a week. Take a manual
`pg_dump` of the tenancy schema before the first signup and rehearse its
restore in an isolated cluster. The free Cloudflare plan allows one rate
limiting rule with a path expression, per-IP counting and a 10 second period.
