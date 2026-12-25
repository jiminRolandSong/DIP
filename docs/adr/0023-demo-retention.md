# 0023 · Seven-day retention for one new synthetic installation

Local validation only. Never schedule global prune or the cross-organization
evaluator for this purpose. The v2 Agent writes observation only.

Before first delivery, independently verify the newly registered synthetic
organization, installation and revision. Only migrator may install
deploy/demo_retention.sql with psql variables org, agent and revision.
Provision a fresh dip_demo_cleanup role without memberships or elevated
privileges. The binding cannot be changed by the caller. Rotation or
revocation stops cleanup. Do not rebind automatically.

The parameterless function locks the installation and removes at most 1,000
matching observations received since enrollment and strictly older than
168 hours. No legacy tables are cleaned. Before hosted use update restore
checks to include the scope and precreate the new role as NOLOGIN.
Separately approve an hourly job with verified TLS and only the dedicated
role. Stop collection on storage pressure or persistent cleanup failures.
No hosted installation or schedule was created.
