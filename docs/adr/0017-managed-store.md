# 0017 · Optional managed tenancy store for synthetic staging

Accepted for local rehearsal. Reuse the tenant functions and revision chain
in a dedicated postgres database. Keep operator metadata, target credentials
and the cluster bootstrap outside this profile. Require verified direct TLS
or an explicitly configured session pooler with independent trust checks.
Keep the Workspace gate local. Agents see only the HTTPS receiver.

An isolated maintenance login can delete expired raw rows across organizations
through a bounded function. This permits cleanup while the Workspace evaluator
is offline. It introduces a sensitive credential and shorter retention can
truncate history. Keep it out of both services. No scheduler is installed.
Shared provider permissions, connectivity and costs require a separate review.
