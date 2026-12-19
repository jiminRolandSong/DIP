# ADR 0008 · Single-operator cloud dashboard

Accepted for M13 implementation and isolated verification. Any hosted activation requires separate approval.

Use the existing PostgreSQL API process and one worker. Reuse the private React dashboard. Keep the public walkthrough independent. The M12 Compose stack assumes local files, lab-only grants and a separate MySQL instance. Keep those settings and the model outside the cloud profile.

An exact host and a digest of a generated 256-bit operator key enable the dashboard together. Use a password manager on mobile. Avoid human passwords, query-string tokens, browser storage, identity providers and new hosted infrastructure for this one-operator use case. Validate the host and the HTTPS origin of form submissions. Terminate TLS at a trusted edge that overwrites the forwarded protocol and prevents direct untrusted access. Cloud database connections retain verify-full.

Use brief server-side sessions for immediate logout and simple revocation on restart. This intentionally requires one replica and one worker. Each login creates a separate random session cookie. Store its digest in memory. An outage or redeployment requires sign-in again. The global attempt budget can be exhausted by an attacker. Restrict ingress to the operator, rate-limit at the edge and keep remote multi-user access out of scope.

Preserve the private headless API when no hostname or dashboard configuration is present. Never expose that profile. Give Railway an opaque readiness endpoint, separate from protected diagnostics. Release checks use a distinct telemetry-only process and the PostgreSQL writer lock. An existing 0004 installation requires no schema changes. Never supply a migrator credential to an API pre-deploy hook sharing the runtime environment.
