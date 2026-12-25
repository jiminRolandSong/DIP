# Deployment plan

M1 ships configuration only. No Railway resources, public domain, deployment token or automatic deployment workflow are required. Use the [Compose instructions](../README.md) today.

## Before provisioning

1. Obtain budget and security approval for a private synthetic environment. Verify regional storage, backup restoration, network isolation, PostgreSQL 16 or 18 configuration and a certificate chain valid for both database hostnames. Verify cloud-to-cloud reachability without any laptop tunnel.
2. Prepare separate persistent PostgreSQL instances for lab and telemetry. Follow the [private bootstrap guide](RAILWAY_KO.md) with an administrator. The deploy scripts stay outside the application image. Keep the observer restricted.
3. Build the reviewed GitHub commit using Dockerfile.railway and railway.toml. Use one replica, disable sleeping and public ingress. The image runs as UID 10001 and listens on the assigned PORT. Allow Railway's deployment health checker. For future private clients review and add their exact service Host before enabling access.

## Release procedure after approval

Set DIP_CLOUD=1 and DIP_CA_FILE to a readable trusted PEM bundle path in both jobs. Set STORE_HOST and TARGET_HOST to certificate-matching private names. STORE_PORT and TARGET_PORT default to 5432. Database names are telemetry and lab. Inject passwords through service-scoped Railway secrets.

- Back up telemetry. Run the image once with only store settings and MIGRATOR_PASSWORD using `alembic upgrade head`. Verify with `alembic check`. Stop on failure.
- Deploy the same image with OBSERVER_PASSWORD and RUNTIME_PASSWORD only. Confirm /api/v1/health returns 200 and expected scope. Check /api/v1/live independently. Verify no public route, credential leaks or access to the workload role. Exercise restart, database interruption and recovery with external uptime monitoring while developer devices are offline. Railway deployment health checks alone do not establish continuous availability.
- On failure stop rollout and restore the last schema-compatible image. Restore from a tested backup for incompatible schema changes. Downgrading 0001 drops target registrations. Rotate compromised secrets and recycle affected services. Measure uptime, restart gaps and cost before expanding use.

## Railway startup diagnostics

In the selected Railway environment open the DIP service Variables tab. Set TARGET_HOST and STORE_HOST to private DNS names without URL schemes. Set OBSERVER_PASSWORD for observer on lab and RUNTIME_PASSWORD for runtime on telemetry. Use secret references matching the provisioned roles. DIP_CA_FILE must name a readable file in the container, such as /etc/ssl/certs/ca-certificates.crt if both server chains are trusted by that bundle. Private CAs require their own trusted bundle. Hostname verification remains mandatory.

Railway sets RAILWAY_ENVIRONMENT_ID. In cloud mode DIP checks required keys together and exits before connecting on missing settings. Local /run/secrets files are for Compose only. A Railway API token or an administrator DATABASE_URL cannot supply these role passwords. Run the isolated migration job before deploying the API.

## Upgrading to M3

Production coordination is required before merging into a branch wired to Railway. Pause automatic deployment of the API and setup service. Preserve volumes and verify a telemetry backup. Stop the previous collector before migrating. Use the reviewed M3 revision with the standalone migration command and only store host, trusted CA and migrator credentials. Run `alembic upgrade head`, `alembic check` and confirm `alembic current` is 0004. Do not rerun bootstrap. Use the verified DIP_CA_PEM bundle instead of DIP_CA_FILE for private CAs. Never supply both.

Deploy one API replica without operator or migration credentials. Check readiness, advancing transactions and GET /api/v1/findings after a UTC minute boundary. Older pending minute slots drain in order. Restricted or absent statements can legitimately produce insufficient assessments. Existing installations need no workload login. Before rollback stop collection and preserve evidence. Downgrading to 0003 removes assessments and their evidence.

For future one-shot setup pin the builder to Dockerfile.setup in the dedicated service settings and verify the file in build logs before adding administrator references. Do not depend on legacy Config as Code for new services. Disable automatic deploys and retries for setup. The API refuses operator credentials even if Railway selects the wrong image.

## M13 operator dashboard

The following procedure is for an approved release to the existing synthetic
Railway installation only. The [design](adr/0008-private-dashboard.md)
keeps the local V2 overlay, public demo, and hosted API independent.

### Before release

- Pause GitHub auto-deploys on DIP and dip-setup before merging. Check the running commit, healthy baseline, backup on independent storage and a verified restore. Keep the previous working image and settings for rollback.
- Keep a single DIP replica, one Uvicorn worker and sleeping disabled. Confirm its source uses Dockerfile.railway and the image default command. Configure the Railway health check as `/api/v1/ready` with a 90-second timeout even if legacy config files are ignored. The health checker sends Host healthcheck.railway.app.
- Require a trusted HTTPS endpoint restricted to the operator. Enforce HTTPS at the edge, overwrite X-Forwarded-Proto, block direct ingress and redact bodies and cookies. Set DIP_DASHBOARD_HOST to the exact lowercase hostname without port or scheme, or use Railway's existing RAILWAY_PUBLIC_DOMAIN. Do not create a public domain automatically. Missing key material on a configured host stops startup.
- Preserve TARGET_HOST, STORE_HOST, OBSERVER_PASSWORD, RUNTIME_PASSWORD and DIP_CA_PEM on DIP. Never attach privileged secrets, DATABASE_URL, the deployment token or DIP_V2. Keep both PostgreSQL servers private with certificate hostnames matching their private names.

### Database gate

M13 stays at 0004. When already verified at 0004, skip schema changes.
For a planned verification or upgrade, stop the collector first. Run the
reviewed Railway image as a one-shot job with no HTTP health check or
automatic restart. Override its command with `python -m dip.release` and
give it only the store connection settings, trusted CA, cloud flag and
MIGRATOR_PASSWORD. Do not run resume or bootstrap. A check at 0003 exits
without changing data. Only after restore verification, run
`python -m dip.release --apply` in that job to move 0003 to 0004.
Both paths check the revision and Alembic drift. A failed check rolls back
the transaction. Stop the release on any failure. Remove temporary secrets.

### API release

Run `python -m deploy.railway` from a checkout of the reviewed commit.
This stages only tracked application sources locally. It does not contact
Railway. Review the SHA and confirm CI. For an approved rollout, use Railway
CLI 5.91.2 with an environment-scoped project token in RAILWAY_TOKEN and
the existing service named DIP. Run from a private operator terminal.

```sh
python -m deploy.railway --apply --commit "$REVIEWED_SHA" \
  --project "$PROJECT_ID" --environment "$ENVIRONMENT_ID"
```

The helper checks the service, generates or reuses .secrets/dashboard-key,
sets only DIP_DASHBOARD_SHA256 via stdin without an intermediate deployment
and submits the same staged tree. Both Dockerfile and Dockerfile.railway
in that tree select the API image. Store the key in a password manager.
Never put it in chat, an argument, a URL, a build log or a shared variable.
Protect the local file. Replacing it and redeploying rotates the key.
The helper does not provision, configure DNS, stop services, migrate databases
or verify live deployment success. A failed upload can leave a staged digest.
Review changes before retrying or restoring the previous settings.

### Acceptance and rollback

On the trusted device check the login form, anonymous metrics rejection,
successful login and two distinct transaction timestamps. Verify fresh
queries and findings responses, pause and resume live views, sign out and
confirm metrics return 401. Check independent uptime and sample continuity
for 24 hours with development machines offline. Check cost, resource usage,
audit events, restarts and alerts. Do not infer uptime from build success.
On failure isolate ingress first, restore the last verified image and settings
and check private readiness. An older image can lack authentication. Leave
telemetry and volumes intact. Never downgrade to undo the UI change.

## M14 deployment boundary

Run only the [disposable account lab](RUNBOOK.md#m14-workspace-lab).
Keep the Railway entrypoint, variables, private networking, branch settings
and migration head unchanged. Never expose the operator service as a signup
endpoint. No hosted account migration or new service is approved.

M15 uses the same disposable boundary. The local script runs the agent
with a short-lived lab environment and a generated TLS certificate.
Keep the agent off Railway and never add its token to the app environment.
No changes to hosted PostgreSQL, networking or secrets are required.

M16 adds a [disposable interactive lab](RUNBOOK.md#m16-register-a-postgresql-agent).
Use a local terminal and browser on the same host. The generated certificate
is temporary. Verify its fingerprint before entering synthetic data. Never
publish the lab port, install its certificate globally or apply t003 to Railway.

## M17 test boundary

Apply tenancy through t005 only through the disposable lab. Keep public 0004,
Railway, the operator service and production credentials unchanged.
The interactive lab runs v2 with a temporary spool and continuous sampling.
Keep the spool on private persistent storage for a restart test. To return
to v1 in the lab rotate the token, stop the v2 agent and use the new token
without --spool. Never share a spool between live installations. The
credential transition intentionally discards queued data for the old token.
There is no automatic destructive downgrade.

## M23.1 · Local staging rehearsal

Follow the [private gateway guide](M23_STAGING_KO.md). The runner uses
temporary t007 telemetry and never calls a hosting provider. Independent
site tests and an isolated Railway staging project require separate approval.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

Only the disposable rehearsal is approved. Provider access, costs, backup and restore, privilege review and independent site tests remain gated.

## M23.2 F · [Private receiver](M23_RECEIVER_KO.md)

Stage only Git-tracked receiver files with python -m deploy.receiver. Require a verified independent restore before any hosted upload.

## M23.2 · [Synthetic live gateway](M23_GATEWAY_KO.md)

Preview the gateway separately. No upload or domain creation is included. Never expose the private receiver directly.

## M23.3 · [Cloudflare ingress](M23_CLOUDFLARE_KO.md)

Preview only. `python -m deploy.receiver --preview-ingress` stages the image
context and `npm run build --prefix worker` bundles the Worker without upload.
There is no apply path. The guide lists the approval gates, variables, key
rotation and rollback for a later deployment. Never add a Railway domain or
TCP proxy to dip-ingress.

## M23.4 · [Hosted agent and workload](M23_HOSTED_AGENT_KO.md)

Preview only. `python -m deploy.hosted` lists the files and variable names of the
three images. There is no apply path. Deploy the target first, then the agent,
then the workload in its disabled state. Give none of them a public domain or a
TCP proxy. Schedule retention before continuous operation. The
[Korean guide](M23_HOSTED_AGENT_KO.md) covers order, rotation and rollback.
