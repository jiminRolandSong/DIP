# 0036 · Scheduled public gauges

The owner approved one separate scheduled Worker at one-minute intervals
within included allowances. This narrows the [exporter](0035-platform-export.md)
to seven public staging gauges. The operator provisions a metrics-only token
directly in Worker Secrets. Keep the non-secret instance number in a Worker
variable. Neither belongs in source control.

Use the fixed public HTTPS feed and regional OTLP endpoint with redirects
disabled. Use a small protobuf encoder checked against the Python decoder.
Disable retries, public HTTP access, preview URLs and application logging.
This adds no Agent, Gateway, storage or ingress configuration. The week
trial, database roles and provider API integrations remain independent.

Review [setup and suspension](../M29_8_CRON.md) before changing any trigger.
