# ADR 0009 · Separate workspace identity from operator telemetry

Accepted for the synthetic M14 lab. ADR 0008 continues to govern private operation.

The existing collector and dashboard share one trusted target. Adding
signup to that process could give new users access to operator data.
Use a separate FastAPI factory in the same repository and a dedicated
PostgreSQL login. Mount only account pages, CSS and the caller's profile.
The public demo remains static. The private API has no signup route.

Each account owns one new organization. A display name never grants
membership. There are no invites, transfers or target bindings. The browser
holds an opaque random session token. PostgreSQL resolves its digest to the
account and organization on each read. This permits immediate logout across
connections. A restart does not revoke unexpired sessions.

Keep t001 in an independent Alembic version table in the disposable tenancy
schema. The default release command continues to manage public revision
0004. Do not associate historical targets with newly registered users.
A future ingest design must bind each installation to a server-issued scope,
keep target credentials local and prove isolation for every telemetry read,
write and background task before enabling those routes.
