# ADR 0010 · Installation-bound outbound sampling

Accepted for an isolated M15 lab. Extends ADR 0009 with machine writes
and a session-scoped read. The operator API and public demo stay separate.

Run a sequential agent near the database. Use the existing PostgreSQL
probe, least-privilege observer and verified TLS. Fix both destinations to
localhost in the lab, disable redirects by using a direct HTTPS connection
and avoid a listener or local queue. A missed poll creates a gap. After a
transient failure try the next poll. Denied credentials stop the agent.

The disposable fixture issues one independent random 256-bit bearer token
per installation. Store only its SHA-256 digest. Resolve the installation
under a row lock and require an advancing 15-second UTC slot within a
bounded clock window. The insert and high-water mark commit together.
Concurrent retries cannot overwrite data. A stolen bearer token can submit
fabricated fresh counters for that installation until revoked. Protect
the token as a secret. Do not treat metrics as trusted audit evidence.

Use schema-qualified functions and fixed search paths under the existing
workspace DB login. Keep raw table access closed. Only the authenticated
owner can read its installations using the session digest. The account
service remains trusted. Hostile network exposure, user enrollment, token
rotation, inactive-data removal and fleet operations need separate review.
