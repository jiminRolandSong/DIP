# ADR 0012 · Installation signals, delivery and in-app incidents

Accepted for M16.1 through M17 in the disposable PostgreSQL lab. No hosted activation.

## Collection and transport

Keep the M15 v1 contract for legacy installations. An explicit private
spool path opts the agent into v2. An independent heartbeat loop continues
when PostgreSQL is unavailable. A poll reports a bounded reason. Only a
distinct poll advances the observation streak. The sender prioritizes
recent samples. Persisted samples have stable event IDs. Never replay a
heartbeat from storage. Use increasing wall-clock nanosecond counters
across process restarts and a random per-process epoch for rate continuity.
A clock regression can suppress heartbeats until the clock catches up.
Use one running agent per installation and synchronized clocks.

The first v2 heartbeat takes over an installation for its token revision.
Deny v1 writes after that point. Rotation changes the credential generation,
retires active incidents and removes the current stream. A new v2 agent
must establish contact again. The existing sample slot watermark survives.
Do not switch back to v1 without rotating the credential.

SQLite uses full synchronous commits, a private directory, a bounded main
database and an owner digest. Changing the token clears the old queue. The
same directory must persist across restarts with the same token. The lab
removes its temporary directory when the walkthrough ends. Live heartbeats
are ephemeral. After enqueue, sample delivery uses retries and idempotent
storage within a one-hour budget. A crash before enqueue, a full disk or a
longer outage can lose data. The status includes queue depth, oldest age,
discard count and a disk error flag. No automatic credential recovery.

## Incident semantics

PostgreSQL uses a transaction advisory lock and a unique active incident per
installation and rule. Each open or recovery transition writes a unique
notice in the same transaction. A separate commit makes queued notices
visible in the account inbox. Pending notices are retried on the next tick
after failure. The operator collector and its alert exporter are independent.
Workspace execution rights are limited to scoped functions and two no-argument
maintenance functions. No API accepts a caller-supplied evaluation clock.

- Agent signal lost uses server time since heartbeat receipt. Two consecutive
  heartbeats no more than 30 seconds apart restore contact.
- Observation failure uses distinct failed polls. Two successful polls
  resolve it. A missing heartbeat cannot prove a database outage.
- Delivery delay compares the last successful contact reporting available
  data with the last timely sample slot. Time passing without a heartbeat
  cannot create a delivery incident. Require two consecutive timely slots
  for recovery. History backfill cannot close an active signal incident.

Default thresholds are 60 seconds and three failed polls. Suppress secondary
evaluation during signal loss. Muting suppresses notices while preserving
incident state. Reevaluate current conditions after expiry. Acknowledgement
does not close an incident. Disabling administratively closes open incidents.
No external messages or model calls. Neither SQL performance nor generalized
wait analysis is an M17 alert input.

## Limits

Single-host synthetic lab, one owner per organization, shared time limit for
signal and delivery. No paging, recipient directory, remote ingress or
production SLO. No monitoring system can report its own complete outage via
its own unavailable inbox. Verify an independent operator health path,
isolation under load, data retention and capacity before any hosted rollout.
