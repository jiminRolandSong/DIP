# M29.6 · Public PostgreSQL measurements

PR #62 remains the public baseline. Its overview, statement ranking, history,
incident traces, forecast and Agent diagnostics already use accepted synthetic
observations. Its checkout, notification, weekly and review scenarios remain
available via Simulation and the offline build. The new hosted tabs use only
the signed feed. A missing reading never selects a scenario.

## Contract

[ADR 0034](adr/0034-public-measurements.md) limits the exception to the
dedicated staging installation. Set DIP_DEMO_METRICS to exactly 1 separately
on ingress and the hosted Agent only after approval. Both default off.
Existing v2 schema, token, TLS, Worker signatures, replay protection, 15 s
polling, visibility backoff, write limits and t007 storage are unchanged.
Verify the deployed Receiver understands both optional blocks before
enabling collection. Unknown fields still fail closed.

Optional additions to GET /live.json follow the existing age-based format.

- measured expires after 45 seconds. Database health reports server uptime,
  database connections, server limit, comparable cache and temp deltas,
  deadlocks and sampled database size. Size is probed at most every five
  minutes and expires after 330 slot seconds or a discontinuity. A missing
  counter block cannot distinguish every permission or collection failure.
- scope distinguishes database-wide clients, visible clients and failure
  codes. Counts exclude the observer. Long means at least 60 seconds.
  Links contain local blocker, local waiter, wait milliseconds, blocker
  idle-in-transaction flag and transaction seconds. Unknown times stay null.
  Up to eight waiters and 16 links. Partial graphs cannot rule out other
  blockers. Labels are meaningless across samples.
- comparisons align with the newest query episodes. Mean TPS before and
  during, percent change, peak waiters and database-wide sample count use
  the same 20 plus four intervals as the trace. M28 completeness checks
  suppress invalid rates. The public detection log covers up to 20 episodes
  and 10 heartbeat gaps in 24 hours. It makes no delivery or recovery claims.
- week contains up to seven rolling days, newest first. Each row counts
  expected, received, available, database-wide and waiting slots. Four
  40,320-bit maps use about 20 KiB of bit storage. Late deliveries can
  fill gaps. The open slot is provisional. This is distinct from the
  closed-slot trial audit and from private durable history. No backfill
  from Supabase. Review uses the M29 coverage rule. The Advisor summarizes
  measured evidence only. Provider requests remain private and require
  explicit owner consent on each submission.
- limited marks dropped older entries. Keep POST samples under 20,480
  bytes by marking oversized statement rankings truncated. No new routes,
  quotas, services, jobs, grants or AI calls. At a sustained 15 s cadence
  each additional 500 bytes per observation adds 20.16 MB per week before
  JSONB, indexes, compression and network overhead. Measure actual growth
  and total provider spend before enabling. Hold at USD 13 projected and
  review stopping at USD 15, Agent 700/800 MB or store 350/400 MB.

## Verification

Run the [M29 checks](M29_BRIEFING.md#verification) plus the following
against isolated fixtures only. The Docker test creates its own cluster.

```sh
uv run pytest -q tests/test_gateway.py tests/test_hosted.py lab/test_ingress.py lab/test_receiver_release.py lab/test_check_live.py
bash lab/check-managed.sh measured
```

## Approval-gated rollout and rollback

1. Wait for the bounded week to finish and verify the actual stop, budget,
   disk, spool, retention headroom and release CI. Record working image and
   Worker versions. Confirm no real data source can use the pinned identity.
2. Verify or upgrade Receiver compatibility first. Keep old senders working.
   Stage the signed ingress with metrics enabled, preserving bindings and
   secrets. Allow signature warmup and check a legacy sample and heartbeat.
3. Enable only the dedicated hosted Agent. Confirm queue drain, no drops,
   fresh signed samples and expected permissions. Never run a second writer
   on the spool. Deploy the compatible Worker assets last. Check both modes,
   byte limits, mobile views and a missing measurement.
4. For rollback restore previous assets, disable extended collection, and
   **drain already queued extended samples through the compatible ingress**
   before reverting ingress and finally Receiver. Preserve all stored data.
   A disclosure risk takes priority over availability. Withdraw reads first.

Single-replica restarts can interrupt the live view and reset history.
The spool can bridge short delivery outages, but Agent restarts can miss
polls. Continuous sampling and zero downtime are not guaranteed.
