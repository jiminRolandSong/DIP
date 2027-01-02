# 0023 · Seven-day retention for one new synthetic installation

[ADR 0047](0047-continuous-demo.md) allows one hosted use for the synthetic
public demo and one reviewer there.

Local validation only. Never schedule global prune or the cross-organization
evaluator for this purpose. See [ADR 0025](0025-demo-counter-pairs.md) for the corrected counter scope.

Before first delivery, independently verify the newly registered synthetic
organization, installation and revision. Only migrator may install
deploy/demo_retention.sql with psql variables org, agent and revision.
Provision a fresh dip_demo_cleanup role without memberships or elevated
privileges. The binding cannot be changed by the caller. Rotation or
revocation stops cleanup. Do not rebind automatically.

The parameterless function locks the installation and removes at most 1,000
matching observations received since enrollment and strictly older than
168 hours. Only paired counters are eligible alongside observations. Before hosted use update restore
checks to include the scope and precreate the new role as NOLOGIN.
Separately approve an hourly job with verified TLS and only the dedicated
role. Stop collection on storage pressure or persistent cleanup failures.
No hosted installation or schedule was created.

## Release record and rollback

Approval for a lab test does not authorize installation, deletion or a timer.
Before installation stop enrollment and ingest. Two operators must compare
the dedicated new synthetic organization, installation and revision from
the enrollment receipt with a separate read-only lookup. Record the
reviewers, UTC time, change ID, protected evidence references, matching
triple and first-delivery status in the restricted change record. Never
record credentials in it or identifiers in CI. Stop on missing evidence,
mismatch, another installation (even revoked), prior data or uncertainty.
An unused row alone does not establish synthetic provenance.

Create the dedicated role NOLOGIN NOINHERIT with no memberships in either
direction. One exception exists. PostgreSQL 16 and later record an ADMIN-only
grant, made by the bootstrap superuser, for a non-superuser creator such as
the Supabase postgres login. That login cannot revoke it. The guard accepts
this single row without SET or INHERIT and rejects every other membership.
ADMIN still lets postgres grant itself the role later, which it can already
do for migrator, the owner of the data. The guard then fails. Check migrator defaults, ownership and role grants. Install with
psql -X -f from a clean session, using the approved triple. On any error
disconnect and inspect the rollback. Re-run deploy/demo_retention_guard.sql
as owner before enabling any separately approved login. Keep login disabled
outside approved runs. Recheck after any ACL change. Never grant the global
maintenance role or expose a general SQL interface.

## Only after separate operating approval

Use verified TLS, one worker and one invocation per hourly transaction.
Set LOCAL lock_timeout to 2s and statement_timeout to 10s in that same
transaction before calling tenancy.prune_demo(). Enforce a 15s client
deadline. The function takes nonblocking transaction advisory lock 235007.
An overlapping call fails with 55P03. Roll back, alert and skip instead of
retrying in a loop. Never widen scope or invoke global prune as a fallback.

168 hours is the eligibility threshold, not the maximum retention time.
At 15-second sampling expect 5,760 rows/day versus 24,000 maximum removals
per day at one 1,000-row batch per hour. Alert on any error or missed run,
two consecutive full batches, rising eligible backlog or database usage
at 80% of the 500 MB plan. Use an independent privileged aggregate check
for backlog and capacity, never grant table reads to the job. Record UTC,
duration, status, removed count and aggregate capacity only. On scope drift,
unexpected access or continued backlog stop the timer, disable the login,
end outstanding job sessions and pause synthetic workload and collection.
Preserve data, investigate and require a new review before resuming.
Revocation and rotation leave old observations intact. Never rebind them.

## Restore gate

Use a separate empty isolated cluster, precreate migrator, workspace,
receiver, dip_maintenance and dip_demo_cleanup as NOLOGIN NOINHERIT.
Restore the tenancy archive with owners and ACLs in one transaction.
Keep all jobs off. Verify t007, exactly one demo_scope row, all three IDs
and enrolled_at against the protected record. Verify the function body
against reviewed source and run deploy/demo_retention_guard.sql. Confirm
receiver and maintenance retain only their own functions and test cleanup
as the dedicated role on disposable fixtures only. On any mismatch keep
the restore offline. The synthetic lab checks a second database and an independent cluster.
Repeat with the approved protected archive before hosted use.
