# M29.17 · Public demo clock investigation

## Read-only evidence

The synthetic staging trial showed active sessions and lock waits while
commit rates and statement means were null. The gateway gated both on
strict history. Ranking also required four consecutive valid intervals.

Daily median receiver statement time minus Agent observation time stayed
between 2.20 and 2.43 seconds on December 27–31 (Korea time). Over the
same days the median receiver time minus PostgreSQL sample time moved
from +0.58 to -2.99 seconds. On January 1 the partial-day values were
+2.24 and -3.64 seconds. PostgreSQL increasingly led both other clocks.
Transport delay, polling delay and integer timestamp precision limit
attribution. Host synchronization and provider cause remain unverified.

For receipts from 2026-12-26 14:12:41 inclusive to 2027-01-01 07:47:00
exclusive UTC, the aggregate audit covered 33,016 observations. Either
endpoint exceeded five seconds in 6,330 intervals. Of those, 6,232
(98.5%) met the [relative interval checks](adr/0043-demo-clock.md).
This estimates counter eligibility only. No history was rewritten.
Statement coverage requires independent checks. Preserve the original
trial verdict and report data delivery separately from valid rates.

## Verification and rollout

Run the focused tests from the repository root after installing the
locked Python and web dependencies and Playwright Chromium.

```sh
uv run pytest -q tests/test_gateway.py tests/test_performance.py lab/test_check_live.py
npm run demo --prefix web
node web/check-live.cjs
node web/check-site.cjs
```

The warning is in the live overview. No external alert or scheduled job
is created. On a warning, compare UTC against independent time sources
on both hosts and check collection latency. Never restart a running
trial to hide skew. Confirm six continuous clean minutes before relying
on incident correlation again.

After the trial and separate approval, release the compatible dashboard
before the synthetic gateway. Verify the warning, local deltas, stale
expiry, normal recovery and the 8192-byte feed limit. Roll back the
gateway first to restore strict suppression. No migration, customer
Agent update or historical backfill is required.
