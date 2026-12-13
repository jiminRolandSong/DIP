# Deployment plan

M1 ships configuration only. No Railway resources, public domain, deployment token or automatic deployment workflow are required. Use the [Compose instructions](../README.md) today.

## Before provisioning

1. Obtain budget and security approval for a private synthetic environment. Verify regional storage, backup restoration, network isolation, PostgreSQL 16 configuration and a certificate chain valid for both database hostnames. Verify cloud-to-cloud reachability without any laptop tunnel.
2. Prepare separate persistent PostgreSQL instances for lab and telemetry. Review the grants in lab/target.sh and lab/store.sh with the administrator. Provision equivalent roles through private administration, never ship bootstrap scripts or administrator credentials to the app. Keep the observer restricted.
3. Build the reviewed GitHub commit using Dockerfile.railway and railway.toml. Use one replica, disable sleeping and public ingress. The image runs as UID 10001 and listens on the assigned PORT. Allow Railway's deployment health checker. For future private clients review and add their exact service Host before enabling access.

## Release procedure after approval

Set DIP_CLOUD=1 and DIP_CA_FILE to a readable trusted PEM bundle path in both jobs. Set STORE_HOST and TARGET_HOST to certificate-matching private names. STORE_PORT and TARGET_PORT default to 5432. Database names are telemetry and lab. Inject passwords through service-scoped Railway secrets.

- Back up telemetry. Run the image once with only store settings and MIGRATOR_PASSWORD using `alembic upgrade head`. Verify with `alembic check`. Stop on failure.
- Deploy the same image with OBSERVER_PASSWORD and RUNTIME_PASSWORD only. Confirm /api/v1/health returns 200 and expected scope. Check /api/v1/live independently. Verify no public route, credential leaks or access to the workload role. Exercise restart, database interruption and recovery with external uptime monitoring while developer devices are offline. Railway deployment health checks alone do not establish continuous availability.
- On failure stop rollout and restore the last schema-compatible image. Restore from a tested backup for incompatible schema changes. Downgrading 0001 drops target registrations. Rotate compromised secrets and recycle affected services. Measure uptime, restart gaps and cost before expanding use.

## Railway startup diagnostics

In the selected Railway environment open the DIP service Variables tab. Set TARGET_HOST and STORE_HOST to private DNS names without URL schemes. Set OBSERVER_PASSWORD for observer on lab and RUNTIME_PASSWORD for runtime on telemetry. Use secret references matching the provisioned roles. DIP_CA_FILE must name a readable file in the container, such as /etc/ssl/certs/ca-certificates.crt if both server chains are trusted by that bundle. Private CAs require their own trusted bundle. Hostname verification remains mandatory.

Railway sets RAILWAY_ENVIRONMENT_ID. In cloud mode DIP checks required keys together and exits before connecting on missing settings. Local /run/secrets files are for Compose only. A Railway API token or an administrator DATABASE_URL cannot supply these role passwords. Run the isolated migration job before deploying the API.
