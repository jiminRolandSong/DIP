# ADR 0003 · PostgreSQL 18 alongside 16

Accepted for M2.5. The two existing Railway services report PostgreSQL 18. Validate both majors on isolated clusters before considering deployment. Keep PostgreSQL 16 as the default local reference. Other majors remain unverified and fail the source probe.

Keep the same observer projections and TLS policy. Resolve the installed statement reset signature at bootstrap because PostgreSQL 18 adds a boolean argument. Preserve numeric source IDs for existing 16 registrations. Prefix 18 identities with the major so an equal database OID cannot silently join history across majors. Same-major replacements still need operator re-registration.

Separate test volumes follow the [official PostgreSQL image layout](https://hub.docker.com/_/postgres). Never repoint an initialized data directory at another major. This decision authorizes no upgrade, downgrade or volume edits. [Deployment](../DEPLOYMENT.md) uses a fresh dedicated pair and separate administrative and migration steps.
