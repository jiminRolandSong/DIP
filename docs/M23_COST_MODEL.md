# M23.4 · Cost model

A projection for planning, prepared on 2026-12-25. It is not a bill and approves
no spending. Local Docker measurements are inputs, not hosted costs. The owner's
planning target is USD 15 a month for everything, taxes excluded.

## Prices used

Read from vendor pages on 2026-12-25. Check them again before a deployment.

| Provider | Price |
|---|---|
| Railway memory, CPU | USD 10 per GB-month, USD 20 per vCPU-month |
| Railway volume, egress | USD 0.15 per GB-month, USD 0.05 per GB |
| Railway Hobby | USD 5 a month, which includes USD 5 of usage |
| Cloudflare Workers Free | 100,000 requests a day, static assets not counted |
| Workers VPC | Free during its beta. Later price unknown |
| Supabase Free | 500 MB database, 5 GB egress, paused after a week without activity, no managed backup |

Sources: [Railway pricing](https://railway.com/pricing),
[Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/),
[Supabase pricing](https://supabase.com/pricing).

## Local measurements

One Docker host, PostgreSQL 18, one 43-minute run through almost every phase of
the default schedule on 2026-12-25. CPU is the average from cgroup counters.

| Service | Mean vCPU | Mean memory with page cache | Peak |
|---|---|---|---|
| dip-demo-target | 0.0281 | 62.8 MB | 121.2 MB |
| dip-workload | 0.0034 | 28.5 MB | 29.9 MB |
| dip-agent | 0.0033 | 54.3 MB | 54.6 MB |
| dip-ingress, without cloudflared | 0.0047 | 55.8 MB | 56.1 MB |
| dip-receiver | 0.0044 | 64.5 MB | 78.7 MB |

- The target database grew from 24.02 to 24.05 MB. Its WAL stayed at 33.6 MB.
- The store received 172 samples. Its table and indexes grew by about 2.9 KB each.
- The agent sent 174 heartbeats and 174 samples, four of each a minute.
- The public side was a local stand-in, so no Cloudflare CPU time was measured.

Reproduce it with DIP_HOSTED_TRIAL=1, see the
[agent guide](M23_HOSTED_AGENT_KO.md#로컬-검증).

## Monthly projection

| Item | Low | High | Basis |
|---|---|---|---|
| Existing Railway services | 6.41 | 8.91 | Estimate in the [gateway guide](M23_GATEWAY_KO.md) |
| dip-ingress | 1.20 | 2.00 | Estimate in the [ingress guide](M23_CLOUDFLARE_KO.md) |
| dip-demo-target | 1.19 | 2.38 | Measured above, then doubled |
| dip-workload | 0.35 | 0.70 | Same |
| dip-agent | 0.61 | 1.22 | Same |
| Agent volume, egress | 0.05 | 0.20 | About 1 GB sent, up to 1 GB stored |
| Cloudflare, Supabase | 0 | 0 | Free plans, while within the limits below |
| **Total** | **9.81** | **15.41** | Before tax |

**The middle of the range fits USD 15. The high end passes it by about USD 0.40.**
The three new services account for USD 2.15 to 4.30 of the total.

The high column doubles local memory and CPU, because Railway bills memory
that includes page cache and its processors differ. The largest uncertainty is
the existing services, which this work did not measure. Compare one full day of
hosted usage with this table before leaving the demo on.

Combining agent and generator would save less than USD 0.35 to 0.70. It would break
credential isolation, so it is not recommended.

## Free-tier use

| Resource | Use | Limit | Result |
|---|---|---|---|
| Worker requests, one agent | 11,520 a day | 100,000 a day | 12% |
| Worker requests, one visible page | 5,760 a day at most | same | 15 pages open all day fit beside the agent |
| Supabase database, 7 days kept | about 115 MB | 500 MB | Fits. Without retention, full after about 30 days |
| Supabase database, 3 days kept | about 50 MB | 500 MB | Fits |

A page polls every 15 seconds, matching the sampling interval, and stops while
its tab is hidden. It polled every 5 seconds before, which was 17,280 requests a
day without newer data. Slower polling by the agent would save little: each
sample is one request and the rules need 15-second slots.

## Storage growth

- **Target.** Fixed row counts. Updates reuse space, and the generator stops at
  256 MB by default. No volume, so nothing accumulates across redeploys.
- **Agent spool.** At most 240 samples, one hour or 8 MB. A full queue of 240 real samples took
  1.0 MB on disk.
- **Telemetry store.** No retention job runs today. `python -m dip.maintenance
  --days 7 --apply` deletes at most 1,000 rows per table in one run, while one
  agent adds 5,760 rows a day. Run it hourly. Six runs a day is the minimum.
  Creating that schedule changes hosted infrastructure and needs approval.

## Overload and an exceeded budget

| Event | Behavior |
|---|---|
| Worker daily limit reached | Cloudflare answers with its own error until midnight UTC. The agent treats that as an outage and keeps one hour of samples. Older ones are dropped and counted. The page shows a delivery failure |
| Many viewers | The ingress limits each source and the total. Extra readers get 429 and back off to 60 seconds. Reads never reach a database |
| Target over its size budget | The generator stops with an error. Observation continues |
| Store near 500 MB | dip.maintenance reports a warning at 80%. Supabase may turn the database read-only above the limit |
| Railway usage near budget | Stop dip-workload, then dip-agent, dip-ingress and dip-demo-target |

Do not rely on Railway's hard usage limit for this demo. It stops every service
in the workspace, including production. Use its email alert and per-service
memory and CPU limits instead.

## Decision points

1. Stop if the first full day projects more than USD 15 for the month.
2. A Supabase paid plan starts at USD 25 and exceeds the target on its own. Stay
   on the free plan with retention, or revisit the budget.
3. Workers Paid starts at USD 5. It fits the target only at the low estimate.
