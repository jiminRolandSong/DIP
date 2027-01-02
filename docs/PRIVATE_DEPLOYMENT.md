# Private staging deployment rehearsal

**Hold provisioning.** Use [ADR 0044](adr/0044-private-assignment.md),
[the private contract](M25_5_CLOUD.md) and [the release review](M29_18_19.md).
The files under [deploy/private](../deploy/private) are offline inputs.
They do not create resources. The templates deliberately omit public
Railway domains, TCP proxies, cron jobs and installer release keys.

## Render the service settings

Run from the repository root with the locked environment. Use the fictional
example in CI. Keep real deployment inventories outside the repository.

```sh
uv run python -m deploy.private_plan < deploy/private/example.json
uv run pytest -q lab/test_cloud_workspace.py tests/test_managed.py tests/test_tenants.py
docker build -f Dockerfile.receiver -t dip-receiver-check .
docker build -f Dockerfile.workspace -t dip-workspace-check .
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
For each service use the repository root, the same reviewed commit and
the indicated config file path. Keep automatic source deploys disabled.
Use the image CMD, a single replica, private IPv6 DNS and no public port.

| Service | Railway config file | Private HTTPS authority | Login |
| --- | --- | --- | --- |
| dip-receiver | /deploy/private/receiver.railway.json | dip-receiver.railway.internal:9443 | receiver |
| dip-workspace | /deploy/private/workspace.railway.json | dip-workspace.railway.internal:8443 | workspace |

Verify Railway injects matching RAILWAY_SERVICE_NAME, RAILWAY_PRIVATE_DOMAIN
and RAILWAY_ENVIRONMENT_NAME. Apply only the corresponding settings block.
Use the Railway secret editor separately per service for each sealed_inputs
name. Paste from a password manager over a trusted session, seal the values
and check the names only. Never put values in Git, CI, shell arguments,
chat, build logs or shared project variables. The two database passwords
must differ. No administrator, migrator, maintenance or provider tokens.
Use DIP_CA_PEM for the database trust chain. Each listener needs a separate
private key and certificate with its own internal DNS SAN. Only the
Workspace receives the receiver trust CA. Never pass a signing key.

## Edge plan

[tunnel.json](../deploy/private/tunnel.json) is the ingress section of a
dedicated cloudflared configuration. Run the connector inside the same
isolated private network. Include its resource usage in the budget.
Keep the tunnel credential exclusively on the connector. Mount only the
public Workspace CA at the indicated read-only path. Add the tunnel identity
and credentials outside Git. Before exposing DNS, validate with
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
2. Near first enrollment use an isolated migrator session to apply the
   [managed invitation overlay](M25_5_CLOUD.md) once. Keep the one-time
   owner code private. It expires in 24 hours. Relock migrator, leave
   maintenance locked and enable only the two service roles when required.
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

## Monthly cost sensitivity

The earlier Railway projection of $11.69 is a historical estimate before
tax. It leaves $1.31 to the $13 review point and $3.31 to the $15 stop.
With an illustrative $12 annual domain renewal, just $0.31 and $2.31
remain respectively for all other costs. For example, another $2.50
would put the total at $15.19 and block rollout. Do not assume a stopped
load generator removes the baseline. Reprice both services, the tunnel,
storage, traffic, monitoring, signing, backups and tax using actual quotes.
Count renewal once, rounded up to monthly cents. Unknown inputs keep the
decision on hold. Use [candidate review](M29_18_19.md) before release.
