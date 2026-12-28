# 0037 · Keep PostgreSQL discovery local and verify receipt in the Workspace

Accepted for [isolated onboarding](../M29_9_ONBOARDING.md).

A socket name is an untrusted hint. Enumerate bounded local metadata and
require the operator to select a port and database independently. Fix the
guided profile to localhost and reuse the existing TLS and permission checks.
No network discovery, account creation on a target, browser credential form
or new provider configuration is needed.

The owner-only connection page uses the authenticated inventory and existing
stream snapshot. Compare revisions before reporting progress. Treat clock
skew, stale delivery and missing observations conservatively. Do not persist
a second connection state. Local pause and resume reuse the release manager
lock and disabled flag. Rotation and permanent revocation remain server actions.
