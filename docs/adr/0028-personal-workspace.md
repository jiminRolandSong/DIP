# 0028 · Local invitation-only workspace

Accepted for synthetic use on one trusted computer.

The existing tenant lab offers open creation of separate organizations
and assumes a single account per organization. To test invitations without
changing hosted roles or existing lab fixtures, provision a fresh local t007
store with a transactional overlay. Reject nonempty organizations. Enable
the profile explicitly on the loopback application. The profile probes its
owner function at startup and refuses managed storage.

A private bootstrap capability creates one owner. An owner issues viewer
capabilities scoped to that organization. Store SHA-256 digests and redeem
with a conditional update in the account and session transaction. A duplicate
handle rolls back consumption. Recheck active membership on each request.
Guard mutations at both HTTP and SQL boundaries and revoke legacy grants.
The application role remains trusted for password verification and session
issuance. Docker and OS administrators are trusted. Invitations prove possession
only. Anyone holding one can redeem it on the local site.

Use separate PostgreSQL 18 containers for telemetry and synthetic shopping.
The workspace process receives only its store credential. The local agent
uses M24 with the observer credential, two verified TLS connections and a
revocable installation token. No customer data, deployment, provider
configuration or changes to the managed migration chain are included.
A hosted version needs a reviewed migration, recovery and delivery design.
