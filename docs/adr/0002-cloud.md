# ADR 0002 · Continuous private Railway hosting

**Accepted for planning and M1 configuration.** Provisioning and remote user access require separate approval.

## Context

The application must eventually operate while the developer's laptop is off. Codex Cloud workspaces, local Compose processes and CI jobs have limited lifetimes. None provides a durable monitoring service.

## Decision

Use Codex Cloud for development and GitHub for review and CI. Build one portable Docker image. Run Compose for development and tests. Target one always-on Railway replica with private connectivity to two independent PostgreSQL services, including a cloud-resident synthetic target. Run migrations as a separate one-shot job. Keep the lab runner and its credentials out of the application. See the [deployment gates](../DEPLOYMENT.md).

## Consequences

Two persistent instances cost more than sharing a database but isolate writes and failures. A single replica can have restart gaps. The M2 ownership and replay contracts still apply to overlapping deployments. The provider must support the required PostgreSQL roles, verified TLS and persistent storage. Validate extension privileges before promising attribution. Keep statement tracking optional. Revisit hosting if private networking, availability or cost cannot meet the approved budget.
