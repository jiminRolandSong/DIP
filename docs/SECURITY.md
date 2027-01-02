# Security boundary

[ADR 0044](adr/0044-private-assignment.md) · Require reviewed store and release assignments for the private hostname.

[ADR 0043](adr/0043-demo-clock.md) · Only the public synthetic projection can recover local rates during clock divergence. Preserve strict private checks. [ADR 0049](adr/0049-steady-clock-offset.md) lets its incident rules run under a steady offset.

[ADR 0042](adr/0042-dipcloud-origins.md) · Keep the static homepage isolated. Only app.dipcloud.dev may serve as a Workspace host within the zone.

[M29.15 desktop HTTPS rehearsal](M29_15_HTTPS_LAB.md) · Use a dedicated loopback lab to verify first delivery and TLS recovery. Keep live enrollment on hold.

[M29.12](M29_12_BETA.md) · Reject the demo destination, scope downloads to owners and verify publisher trust independently.

[M29.11](M29_11_DESKTOP.md) requires explicit local endpoint selection, user-scoped Windows DPAPI or private Linux profiles, verified TLS and signed distribution. No Docker management permissions.

[ADR 0038](adr/0038-private-cloud-first.md) binds an owner-only installer to the private workspace host by detached signature. Require independent Windows publisher verification. Keep secrets out of arguments, download URLs, packages and logs.

[ADR 0037](adr/0037-private-connection-check.md) limits discovery to local socket metadata. Never infer ownership from a socket or transmit connection details to the Workspace.

[ADR 0036](adr/0036-scheduled-public-gauges.md) allows only a metrics write secret for the scheduled public probe. Keep all provider administration credentials out of the Worker.

[ADR 0035](adr/0035-platform-export.md) restricts platform telemetry to bounded aggregates from staging. Use a dedicated read-only store identity and a separate metrics-only ingestion token.

[ADR 0034](adr/0034-public-measurements.md) permits only aggregate measurements and per-snapshot anonymous links from the pinned staging installation. Keep the extended profile off by default. Revoke and withdraw reads together in emergencies.

M1 supports trusted single-user Compose in Codex Cloud or locally with disposable synthetic data. Host and Docker administrators can read secrets. Future continuous private Railway operation requires the [deployment gates](DEPLOYMENT.md). No public access is authorized. Require verified TLS, private networks, per-service secret rotation, audited access, encrypted backups and tested recovery before hosting. Review authentication and authorization before any remote user traffic.

## Identity and access

| Principal | Allowed | Excluded |
|---|---|---|
| Target observer | CONNECT to the lab database, approved statistics reads and required function execution | Object ownership, workload role membership, table writes, schema creation, temporary objects, administration |
| Lab runner | Seed and update a dedicated synthetic schema, hold bounded transactions | Repository access, arbitrary connection destinations |
| Repository runtime | Read/write telemetry, retention and advisory lock | DDL and target writes |
| Bootstrap and migrator | Provision their respective disposable database or repository schema | Runtime use |

Use distinct unprivileged logins. Provision separately. Review inherited and PUBLIC grants, including TEMP, schema CREATE and function EXECUTE. Use explicit read-only transactions, fixed schema-qualified projections, a trusted search path and bound parameters. Read-only mode alone cannot protect against every side effect. Disallow arbitrary SQL, EXPLAIN ANALYZE, statistics resets and extension installation by the observer.

**Visibility trade-off.** A separate observer may lack cross-role query identifiers. Start restricted and report unavailable attribution. For the isolated lab only, evaluate granting pg_read_all_stats to the observer if M1 confirms it is needed. This can reveal other sessions' sensitive statistics including SQL. Document the grant, limit it to the disposable cluster and revoke it after the experiment. Never silently broaden access. See PostgreSQL on [predefined roles](https://www.postgresql.org/docs/16/predefined-roles.html), [privileges](https://www.postgresql.org/docs/16/ddl-priv.html) and [read-only transactions](https://www.postgresql.org/docs/16/sql-set-transaction.html).

## Controls and verification

- Mount per-service local secret files outside version control with restrictive host permissions. No embedded passwords, command-line DSNs or credentials in manifests. Rotate by replacing the secret, recycling the connection and revoking the old credential. Use ephemeral CI credentials.
- Publish only the app on loopback. Keep databases on private Compose networks. Restrict Host headers, disable cross-origin access, serve local assets and reject mutation routes. Remote access requires a new review covering authentication, authorization and TLS.
- Use allowlisted fields at collection and serialization. Exclude query text, plans, parameters, user names, client addresses and raw exceptions. Log safe error codes, durations and correlation IDs. Treat opaque IDs as potentially linkable. Apply the [retention policy](DATA_MODEL.md).
- Lab writes require a dedicated Compose lab profile, fixed destination, matching disposable database marker and lab role. Fail closed before any write on mismatch. Cap clients and timeouts, always roll back the holder and close sessions. Never use an observer connection for simulation.
- Test with synthetic canaries in credentials and SQL. Inspect logs, stored fields, errors and API responses for leaks. On exposure stop collection, revoke credentials, remove affected local artifacts and repeat the canary test before resuming. No external model calls in MVP.

## M1 grant baseline

Observer needs LOGIN, CONNECT on lab, existing PUBLIC statistics view reads and public schema USAGE for extension reads. Keep the standard pg_stat_statements(boolean) execution and info view read for optional probes. No workload schema rights, TEMP, database or schema CREATE, reset function access or predefined monitoring role is needed for restricted operation. Role defaults and adapter transactions both request read-only access. ACL tests explicitly switch to read-write to test independent enforcement. This assumes the reviewed disposable schema and grants. Re-audit all memberships and executable functions after any change.

The disposable test project alone grants pg_read_all_stats temporarily and revokes it before removal. Never grant it to the default development or hosted observer. [ADR 0022](adr/0022-hosted-agent-workload.md) defines the exception for one isolated synthetic cluster and [ADR 0048](adr/0048-ordinary-databases.md) the one for a database whose owner opts in. The migrator owns the target table. Runtime gets only SELECT, INSERT, UPDATE and DELETE on that table. The API receives neither workload nor migration credentials.

### Ordinary databases

[ADR 0048](adr/0048-ordinary-databases.md) sets the rule outside the lab. TEMP
that comes only from PUBLIC is accepted and reported as a warning. Superuser,
role or database creation, replication, RLS bypass, CREATE on the database or any
schema, a direct TEMP grant and membership in other roles stay refused, and the
local check names the one it found. The recommended
statistics access is `dip/observer-functions.sql`, three functions that return
numbers only. `deploy/observer-stats.sql` is the alternative direct grant. With it, whoever holds the observer password can read SQL text and
session details of the whole server. DIP reads only identifiers, counts
and times.

## M2 runtime access

Revision 0003 narrows the M1 target grants. Runtime can select and insert registrations and refresh only their capabilities. It cannot change the registered identity or delete a target. History tables allow SELECT and INSERT. Only sample and query_group allow DELETE for retention. Points cascade with their parent. No additional observer privileges are required. The workload OID and numeric statement identity stay inside the repository. The metrics API excludes engine keys, SQL and raw driver exceptions.

Before replacing a source, stop collection and re-register it with a new generation. A database OID mismatch stops sampling. OIDs may be reused across clusters, so operator verification is still required.

## M3 evidence

Revision 0004 grants runtime SELECT and INSERT on analysis tables, DELETE on assessment for retention and column UPDATE on sample.analysis_state only. Cascading deletion removes associated findings and evidence. No additional source permissions. Absence of the optional workload role is safe. Membership still fails the probe. Operator credentials stop API startup before the first connection.

### M4 experiment isolation

Run only against disposable Compose projects on a trusted lab machine.
The runner generates per-project credentials and checks the cluster marker,
database, login and privileges before synthetic workload writes. The marker
guards against routing mistakes. It cannot authenticate a hostile server.
Only the lab observer temporarily receives pg_read_all_stats to see synthetic
statement statistics. The cleanup trap attempts revocation before dropping
the project volumes. After a hard kill verify that the exact disposable
project is removed. Keep raw captures local. Never transfer this grant,
workload login or runner into a hosted environment.

## M5 local interface

Serve only the local build at the loopback port. The browser uses same-origin
GETs, local scripts and styles, text rendering and a restrictive document CSP.
No third-party assets or browser storage are required. The Railway image omits
the build and the application suppresses these routes under cloud flags.
The optional M4 review window starts only after the sampler finishes, with
the ordinary API credentials. The synthetic observer retains the lab statistics
grant until project cleanup. Never expose the review endpoint publicly.

## M6 public and model boundaries

[ADR 0005](adr/0005-explanations.md) permits only static synthetic examples
on Pages and user-initiated local wording selection. No hosted inference,
model download request, additional secrets, public API or database grant.
Never deploy the private dashboard bundle or measurement artifacts to Pages.

## M7 operations

Enable the monitoring overlay only on a trusted local machine. Its anonymous
Grafana viewer can query the dedicated Prometheus data source. Keep both
isolated from other data sources and all public ingress. The API accepts
the additional internal Host dip-scrape only in local monitoring mode.
No new grants, tokens, secrets, SQL or model access. All labels are static.
See [ADR 0006](adr/0006-monitoring.md).

## M8–M12 local-only access

Only the v2 overlay requires authentication. Keep it on loopback in a trusted
single-operator environment. Basic credentials are replayable and browsers
can cache them. Close the private browser session after use. Never forward
the port, expose the app through a public tunnel or reuse these tokens elsewhere.
The API reads a directory of account records on each request. Tokens contain
32 random bytes. Store only SHA-256 digests and target assignments. Reissue
or revoke offline. Previously loaded data remains visible to its recipient.
Only global liveness and the common static JS and CSS bypass authentication.
The default Compose stack and existing private cloud paths retain their
original access assumptions. The v2 workspace refuses cloud mode.

The pinned MySQL observer requires exact column grants, certificate and host
verification, and read-only sessions. Only the synthetic lab may use the
observer because the statistics include server-wide counters. Local TLS
material expires after 365 days. Regenerate both key and certificate together
and recreate MySQL, API and benchmark containers before expiration. Keep
volumes and passwords. Use a separate token per user and keep the account
directory private. Neither target isolation nor model access is intended as
a security boundary against a Docker administrator.

## M13 hosted operator

[ADR 0008](adr/0008-private-dashboard.md) supersedes the M5 cloud asset exclusion
only for an explicitly configured host with a generated key digest. Protect
telemetry, diagnostics, JS and OpenAPI. Only sign-in, its stylesheet and
liveness are anonymous at the configured origin. Readiness for Railway and
loopback returns one boolean. Host matching is routing, never authentication.
The trusted edge must enforce TLS and prevent forged forwarded protocol headers.

The private operator signs in with a machine-generated 32-byte random key.
The server compares SHA-256 digests in constant time. POST requests require
the exact HTTPS Origin. Login accepts a bounded form with 12 attempts per
minute per worker. Session cookies are Secure, HttpOnly, SameSite Strict and
host-only. At most eight sessions last up to 30 minutes without sliding
renewal. Logout revokes one session. Restart revokes all. Keep audit logs of
successful and rejected sign-ins and logout, without bodies, cookies or keys.
Previously displayed data cannot be withdrawn from another device. This
single-operator method lacks MFA and individual attribution. Keep the edge
private and require a new security decision before broadening access.

## M14 identity lab

Bind to loopback with TLS and proxy headers disabled. Require the exact
localhost:8444 host and matching HTTPS Origin on POST. The workspace role
can execute five account functions and two M15 agent functions with a fixed search path.
It has no direct account or telemetry table access. The account service
is trusted to verify passwords and issue sessions. Compromise of its DB
credential would allow impersonation. Keep it outside all other profiles.

Use Argon2id, two concurrent hash operations and 20 attempts per worker
per minute. Only SHA-256 digests of random 256-bit session tokens persist.
The Secure, HttpOnly, SameSite Strict host cookie expires in 30 minutes.
Limit each account to eight sessions. Expired sessions are rejected on
read and pruned on issuance. Run without access logs and never record forms.

The lab lacks distributed abuse controls, recovery, MFA, verified signup
and security audit events. Duplicate handles can reveal registration.
Require a separate threat review before any external traffic.

## M15 machine boundary

The only exception to browser Origin enforcement is an exact POST to
`/api/v1/agent/counters`. Require HTTPS, the configured lab Host, one
Bearer token and uncompressed application/json up to 256 bytes. Reject
Origin, cookies, query strings and unknown fields. Never log authorization
headers or submitted bodies. Agent credentials cannot open a session.
The workspace never receives the target password. The agent subprocess
receives no workspace, migrator, runtime or administrative credentials.

Respond with 201 for an insert, 409 for a repeated or decreasing slot,
422 for invalid counters or timestamps outside server time −60 to +5
seconds, and 401 for unknown or revoked credentials on valid payloads.
Use only synthetic data and ephemeral credentials. Before remote use,
review the controls in [ADR 0010](adr/0010-agent.md).

## M16 owner operations

The two additional workspace functions manage and list installations by
session. Require exact HTTPS Origin and an active owner session. Accept
only alias on registration and installation UUID plus revision UUID for
rotation and revocation, along with the action. Reject unexpected fields.
Never send secrets in URLs, command arguments, logs or browser storage.
Treat the one-time token page and clipboard as sensitive. Rotate on
suspected exposure. See [ADR 0011](adr/0011-enrollment.md).

## M17 boundaries

V2 machine POSTs require the same exact Host, TLS and single Bearer header
as v1. Reject cookies, Origin, query parameters, compressed bodies, unknown
fields, heartbeats over 2 KiB and samples over 20 KiB. Preserve the v1 limit of 256 bytes. Owner
forms require exact Origin, a live session and current installation revision.
The history cursor binds the session, installation and time range. Scope
every lookup through the database session and current installation. Raw
table privileges stay revoked. Maintenance can evaluate and dispatch only
through fixed functions. All profile restrictions from M16 remain in force.

Protect the SQLite directory with mode 0700 and a dedicated OS user. It
contains aggregate metrics and a credential digest. The file is not encrypted
by DIP. Use encrypted storage before persistent use outside the disposable lab.
No raw SQL, database names, passwords, hosts or arbitrary error text belong
in payloads or logs. See [ADR 0012](adr/0012-alerts.md).

Tenancy t005 keeps both inner ingest functions private. The MySQL agent
requires verified localhost TLS and the same exact observer grants as the
Compose lab. Do not grant statement text or change production privileges.

M18 permits only typed query counters, per-credential pseudonyms and
quality markers. Treat aggregate timing as sensitive. The optional local
model receives fixed questions and two formatted observations. No aliases,
IDs, SQL, evidence keys, dates or user prompts. Trust the host and restrict
access to loopback port 18080 before opting in. The model can reorder
evidence only. Never publish this endpoint or the workspace.

## M19 · Remote boundary

Receiver traffic is restricted to authenticated v2 POSTs with an exact
HTTPS authority. Reject forwarded headers. Cap concurrent requests at
16 per process with a six-second application deadline. Preserve separate
tenant quotas in t006. Never place an agent secret in the receiver.
See [installation and rotation](AGENT_INSTALL.md).

The M21 client downloads only the checksum-pinned public Iris data.
Workload identities can create tables only in disposable lab schemas.
Sysbench has no network and uses a local socket plus a generated private
password file. The receiver never receives credentials, rows or SQL.
The reporting tool retains aggregate numbers only.

The [M23.1 gateway](adr/0016-staging-gateway.md) is a trusted TLS
terminator. Isolate its keys and disable request logging. Only the
receiver holds the restricted telemetry credential. Keep management
routes and database ports off both uplinks. No public ingress is approved.

## M23.2 · [Optional managed store](M23_SUPABASE_KO.md)

Keep tenancy outside the Data API. Separate migrator, Workspace, receiver and maintenance credentials. The cross-tenant pruning role must stay offline between approved runs.

## M23.2 F · [Private receiver](M23_RECEIVER_KO.md)

Allow at most 40 requests per rolling second per receiver process before token verification. Preserve tenant quotas and reject forwarded headers. Never configure public networking on the private receiver.

## M23.2 · [Synthetic live gateway](M23_GATEWAY_KO.md)

One approved synthetic token fingerprint only. Verify edge isolation, source limits, scheme handling and log redaction before release. No hosted access is approved.

## M23.2 · Gateway peer verification

ADR 0020 requires exclusive socket peers and per-source quotas. CI checks isolated peer rejection and container logs. Provider evidence remains mandatory before launch.

## M23.3 · [Cloudflare ingress](M23_CLOUDFLARE_KO.md)

The gateway trusts a signature, never an address or a forwarded header.
HMAC-SHA256 covers method, path, public host, client address, body digest,
token digest, timestamp and nonce. Signatures last 30 seconds and work once
per process. Two keys may overlap during a rotation. A signature does not
replace the installation token, which the receiver still authorizes.

Cloudflare terminates public TLS, so the Worker and cloudflared can read the
agent token. Restrict the account accordingly. An account administrator can
change the tunnel route, read live tunnel logs or replace the Worker.
Keep Workers Logs, traces and Logpush off, and use one synthetic installation.
See the threat model in [ADR 0021](adr/0021-cloudflare-ingress.md).
No hosted access is approved.

## M23.4 · [Hosted agent and workload](M23_HOSTED_AGENT_KO.md)

The target, the generator and the agent are separate services and none holds
another's secret. The target stores SCRAM verifiers only. Both clients verify its
certificate and name. The observer is read-only and cannot read application
tables. The workload login has no attributes or memberships and cannot change
its own kill switch.

One exception to the statistics rule above is approved. The observer of the
isolated synthetic M23.4 cluster may receive pg_read_all_stats when an operator
sets DIP_OBSERVER_STATS=1. It is off by default. It must never be applied to
production, Supabase or a personal project database. Customer databases need the
owner's opt-in under ADR 0048. Raw SQL
stays out of telemetry. A test rejects any new grant elsewhere in the code.
Conditions and residual risk are in [ADR 0022](adr/0022-hosted-agent-workload.md).

The hosted agent starts as root only to claim a Railway volume and drops to UID
10001 before it connects. No hosted access or workload is approved.

The [demo retention release gate](adr/0023-demo-retention.md) requires
independent enrollment evidence, a dedicated role and post-restore ACL
checks. No global cleanup fallback or automatic rebinding is permitted.

The public site carries one live feed and static examples
([ADR 0024](adr/0024-one-public-site.md)). The feed may rank query groups of the
synthetic database by a local number. Never send a group hash, SQL text or the
data of another installation. Accounts, tokens and registration stay private.

## M24 local preview

[ADR 0026](adr/0026-local-agent-cli.md) covers local PostgreSQL setup.
Protect the profile, queue and local health metadata with a dedicated OS
account and private storage. No customer deployment or public enrollment.
Do not place keys, credentials or SSH output in Git. Database password
and receiver token stay on separate authentication paths.

### Offline release trust

[ADR 0027](adr/0027-offline-agent-releases.md) defines the local bootstrap
and signature boundary. Independent key authentication precedes pinning.
Use a dedicated signing identity. Never distribute the private signing key
to the agent, store it in Git or use the Railway access key for signing.

For [local onboarding](adr/0028-personal-workspace.md), protect terminal output, the private home directory and Docker access. Compare the TLS fingerprint before entering a code. Only the agent uses the shop observer credential.

## M25.5 · Private workspace

[ADR 0029](adr/0029-private-workspace.md) requires a dedicated TLS origin and receiver, an empty store, verified role separation and no public demo forwarding. The deployment hold remains in force.

## M26 · Database health

[ADR 0030](adr/0030-database-health.md) requires opt-in private health collection, no additional observer grants, no free-form data and rejection at the public gateway.

## M27 · Session evidence

[ADR 0031](adr/0031-session-evidence.md) prohibits raw session identifiers and free text in session observations. No new runtime grant, session cancellation or public demo access is authorized.

## M28 · Incident replay

[Replay](M28_REPLAY.md) uses existing private identity and revision checks in one read-only snapshot. No additional target grant, public route, raw query, client identifier or external delivery.

## M29 · Weekly reports and evidence review

[ADR 0033](adr/0033-consented-review.md) limits optional external review to one owner-approved prompt and a constrained choice of check and evidence. Public pages and GET requests never trigger this path.

[ADR 0045](adr/0045-light-demo.md) limits synthetic light reads and distinguishes verified quiet intervals from missing measurements.
