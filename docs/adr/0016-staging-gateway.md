# 0016 · Rehearse a private HTTPS gateway before independent site tests

Accepted for the disposable M23.1 profile only. Keep ADR 0015 direct
ingestion available. Use a pinned NGINX build on two agent uplinks.
Terminate TLS and establish a second verified TLS connection to the
receiver over an internal network. Match the external authority before
setting a fixed upstream Host. Use receiver.test for upstream TLS identity.
Only the receiver joins the telemetry network.

The gateway can see bearer credentials and event bodies in transit.
Treat it as trusted infrastructure. Give it no DB credentials, upstream
private key, application secrets or persistent storage. Disable access
logs. Forward only the required client headers and reject browser context.
Retain the existing receiver authorization and organizational quotas.
Reject traffic when the upstream certificate cannot be verified.

The profile trades an extra hop and key lifecycle for route isolation,
bounded bodies and source limits before application work. The lab has
direct client IPs. A hosted proxy may collapse sources onto a shared IP.
Review that topology and failed-auth controls before any external use.
Never enable arbitrary forwarded-header trust to recover source addresses.
