# 0038 · Make hosted workspaces the primary DIP product

Accepted for implementation and synthetic rehearsal. Rollout requires separate approval.

The owner chose a cloud SaaS product. Customers sign in to a private hosted
Workspace, register an alias, download the Agent and enter database settings
on their own computer. A local Workspace and Docker shop remain optional
engineering fixtures. Keep the public synthetic demo on a separate origin,
network and store. Never use its receiver or history for personal records.

Reuse the M25.5 invitation, TLS relay and managed role boundary, M24 profile
and release launcher, and M29.9 delivery receipt. Keep all target credentials
and the target CA on the PC. The installation token is a scoped bearer
credential, shown once and valid until rotation or revocation. The operator
invitation is a separate single-use credential. Never embed either in a URL
or installer. Route authenticated live reads through the existing session
and tenant functions. No new schema, public route or AI permission is needed.

The first Windows setup targets existing Ubuntu WSL2 installations because
the Agent uses POSIX locking, private file modes and Linux TLS paths.
Bundle the Agent and locked dependencies with a fixed Workspace hostname.
Require a reviewed, signed installer before offering a download. Keep
updates manual and preserve the separate M24 signature checks. A native
Windows agent, database provisioning and a public signup service are future
work. See [M29.10](../M29_10_PRIVATE_CLOUD.md) for boundaries and release gates.
