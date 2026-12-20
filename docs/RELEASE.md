# M20 release readiness

Only the existing fixed-data walkthrough is a candidate for public distribution.
The workspace, agent receiver, model, database ports and operator UI stay private.

## Review a static candidate

1. From a clean checkout use Node 24, Python 3.12, uv, and Playwright Chromium.
   Run `uv sync --locked`, `npm ci --prefix web`, then `bash lab/dashboard.sh`.
2. Run `uv run pytest -q lab/test_public_release.py` and
   `uv run python -m lab.public_release`. Record the commit and printed
   SHA-256. Inspect the ZIP in measurements. The command verifies the
   exact offline CSP and asset references and emits four files plus an
   empty .nojekyll. It performs no upload.
3. Review the generated JavaScript and CSS for secrets and real data.
   File names and CSP checks alone cannot establish content safety.
   Verify the demo scenarios offline and the repository checks on the same commit.
4. Keep a verified copy of the previous static bundle. Publication requires
   owner approval. If approved, verify the deployed bytes, Pages subpath and
   all six tabs including the simulated agent outage and the recorded benchmark results. Restore the previous bundle on mismatch or failed navigation.

## Live service decision

**Hold.** A static demo pass does not authorize a hosted application.
Record evidence for every gate before requesting a separate launch decision.

| Gate | Required evidence before launch |
|---|---|
| Network and authentication | [Independent site trials](M19_REMOTE_KO.md), isolated staging, certificate rotation, private management path and revoked token tests |
| Abuse and isolation | Edge body, request and connection limits, failed-auth throttling, tenant burst tests and audit review with redacted logs |
| Cost | Approved budget for compute, private storage, egress and backups. Measure sustained load and agree on alerts and shutdown thresholds |
| Recovery | Independent encrypted backup, timed restore with tenant and evidence checks, retained rollback image and a rehearsed rollback |
| Operations | Named owner, 24-hour unattended collection, independent monitoring and incident procedure from the [deployment guide](DEPLOYMENT.md) |

No real domain, Railway staging connection, customer data or paid service
is required to build the review artifact.
