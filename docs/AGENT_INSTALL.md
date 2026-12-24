# Remote agent installation and recovery

Use a disposable synthetic installation. The bundled receiver requires
direct TLS. No public ingress or hosted deployment is part of this guide.
For the automated rehearsal, install the [workspace prerequisites](RUNBOOK.md#m14-workspace-lab)
and run from the repository root on Linux with Docker Compose v2.

```bash
docker build -f Dockerfile.agent -t dip-agent:m19 .
CHROMIUM_PATH=/usr/bin/chromium DIP_TENANT_TEST=1 DIP_REMOTE_TEST=1 bash lab/check-resume.sh
```

Omit CHROMIUM_PATH for Playwright-managed Chromium. For a managed build
proxy pass `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt` to the
build. The fixture uses its own keys and cleans up its databases. Set
DIP_PREVIOUS_IMAGE to a locally cached compatible image to test an upgrade
and rollback. Otherwise this tests recreation of the same build.

## Prepare a private installation

1. An operator provisions the isolated tenancy schema through t007 and a
   separate receiver login as in [the fixture](../lab/remote.sh). Grant
   CONNECT on telemetry, USAGE on tenancy and EXECUTE only on
   tenancy.remote_push(text,boolean,jsonb). Keep the workspace private.
   Run `uvicorn dip.receiver:create_app --factory --host 0.0.0.0 --port 9443 --ssl-certfile /tls/server.crt --ssl-keyfile /tls/server.key --no-proxy-headers --no-access-log`
   on the isolated receiver network with DIP_CLOUD=1, DIP_RECEIVER_ORIGIN,
   STORE_HOST, STORE_PORT, DIP_CA_FILE for the store and RECEIVER_PASSWORD.
   Never supply target credentials to the receiver.
2. Register a new alias in the private workspace. Save the one-time token
   directly to a private file on the agent host. Use a new installation per
   target and a unique Compose project name per installation.
3. Create a dedicated directory outside the checkout, owned by container
   UID 10001 with mode 0700. Supply files readable by that UID. Use mode
   0400 for token and password. Keep credentials out of shell history.
   Mount only these five files.

| File | Contents |
|---|---|
| agent.toml | Local settings as below |
| token | Installation bearer token |
| password | Read-only observer password |
| cloud.crt | PEM trust bundle for the HTTPS receiver |
| target.crt | PEM trust bundle for the target database |

```toml
endpoint = "https://ingest.test:9443"
engine = "postgresql"
host = "target.test"
port = 5432
database = "lab"
```

Replace the examples with isolated DNS names in the respective certificates.
Use mysql and port 3306 for MySQL 8.4. The database setting selects the
MySQL digest schema. Command counters remain server-wide. Prepared transactions can be invisible to the explicit COMMIT counter. See the [protocol check](M21_BENCHMARKS.md#why-the-sysbench-protocol-matters). Use the exact
[observer grants](../lab/mysql-init.sh) or the [PostgreSQL profile](SECURITY.md).
Restrict outbound traffic at the host firewall to DNS, target and receiver.

## Check and start

```bash
export DIP_AGENT_DIR=/srv/dip/orders
export COMPOSE_PROJECT_NAME=dip-orders
export COMPOSE_FILE=compose.agent.yaml
docker compose config --quiet
docker compose run --rm --no-deps agent --check
docker compose run --rm --no-deps agent --once
docker compose up -d --no-build agent
```

Check validates files offline. Once requires a successful observation,
heartbeat and empty queue. Allow the next 15-second slot before restarting.
Refresh the workspace and verify advancing timestamps, correct engine and
no drops. A denied token stops the process. Compose retries failures up
to three times. Correct the configuration before restarting.

## Upgrade and roll back

Keep the project name and private volume. Record the previous immutable
image reference, verify the new image locally, then stop the old process
with `docker compose stop agent`. Back up the stopped volume on encrypted
storage. Set DIP_AGENT_IMAGE to the new reference, repeat the offline
check and start with `docker compose up -d --no-build --force-recreate agent`.
Check delivery and queue depth. For a compatible rollback repeat with the
previous reference. Never run two writers or use down -v during upgrade.
Changing endpoint or target requires a new installation and volume.
Rotation discards the previous credential's pending packets. Drain first
unless immediate revocation is needed. Retire the installation in the
workspace and confirm the old credential is rejected.
