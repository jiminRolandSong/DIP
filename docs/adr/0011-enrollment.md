# ADR 0011 · Owner-managed installation credentials

Accepted for the disposable synthetic lab. Extends ADR 0010.

An owner registers a PostgreSQL alias in the workspace. The local agent
chooses its target and supplies observer credentials locally. A label
identifies an installation and gives no network authority. The lab keeps
both destinations on localhost. One installation represents one source.

Use the existing HTTPS session and exact Origin check. On registration or
rotation, generate a random 256-bit token and deliver it once in the
no-store response. The database receives only the digest. A lost response
requires rotation. Never recover or re-display an existing token.

PostgreSQL resolves the organization from the session. Serialize owner
mutations on the organization row and compare a revision UUID on rotation
or revocation. This prevents stale forms from replacing newer credentials.
The existing ingest row lock orders writes against credential changes.
Revocation is terminal. Reusing a released alias creates a fresh UUID.
Preserve the sample high-water mark across rotation to reject replays.
Hide old samples from current status until the new token advances it.

A stolen session could issue new tokens. Before public use, require a
separate review of reauthentication, abuse controls, audit events,
credential expiry, inactive data retention and recovery.
