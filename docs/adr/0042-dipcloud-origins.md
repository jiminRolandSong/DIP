# 0042 · Separate the homepage from private enrollment

Accepted for implementation. Hosting requires independent approval.

A visitor can explore DIP before creating an account. Using a common host for
static content and private traffic would put enrollment and ingestion behind
the same routing rules as public assets.

Serve only the static homepage at dipcloud.dev. Its only external navigation
is an explicit link to the existing synthetic demo. Keep its chart in memory
with fixed example values. No cookies, account forms, downloads or API calls.

Reserve app.dipcloud.dev for the private Workspace. Reject the apex and every
other name in the zone in the shared public host validator. Preserve other
independent lab domains. Pin the intended host at build time. Host validation
alone cannot establish private storage isolation or publisher identity.

Deploy and roll back each origin independently. Keep Workspace cookies host-only.
Never proxy private paths through the demo or attach a wildcard route.
See the [release checks](../DIPCLOUD.md).
