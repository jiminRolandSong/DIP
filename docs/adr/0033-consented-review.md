# 0033 · Authorize one outbound evidence review per submission

Accepted for implementation and simulated provider tests. Live provider
use and rollout require separate approval.

Operator preference permits external review only with explicit consent.
Use the private Workspace as the sole caller. Keep database credentials
on the Agent. Reuse authenticated HTTPS, exact Origin and owner checks.
Expose no arbitrary prompts, SQL, raw identifiers, tenant labels, timestamps,
graph nodes, URLs or API keys to the model. Fixed provider destinations
receive a minimized prompt with bounded aggregate evidence.

The server keeps at most 128 pending ticket records per process, keyed by
random capability, with a session digest, resource reference, provider,
expiry and prompt digest. Consume under a lock before re-reading authorized
evidence. Revalidate ownership and the payload digest before sending.
Cross-process routing or restart can invalidate a preview. Fail closed.
A provider sees network metadata and can retain submitted aggregates
according to its policy. Consent cannot retract a completed request.

Use one concurrent call per process, a five-second socket timeout, no
redirects or retries and a 16 KiB response ceiling. Accept only a listed
check and evidence index. Render all claims from local measurements.
The public Worker remains independent under ADR 0024.

Weekly aggregates run under a fixed search path and an identity-scoped
security definer. Only seven rows of aggregate evidence are returned.
No new direct table privilege, retention process or persistent report.
See the [operator guide](../M29_BRIEFING.md).
