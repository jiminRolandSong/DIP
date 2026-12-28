# Explore DIP

These are Playwright captures of the application at 1920 × 1080 in dark mode.
All requests are intercepted locally. Even screens labelled **Live** use the
site test fixture here. Visit the [public trial](https://dip-ingress.dip-staging-741e6515.workers.dev/)
for current availability. The [offline walkthrough](https://jiminrolandsong.github.io/DIP/)
uses examples and recorded results.

## Overview

The public UI aligns transaction rate, mean statement time, active sessions and lock waits. A shared time axis makes the onset of contention visible.

![Overview with a scripted contention phase](screenshots/overview.png)

## Query diagnostics

Select a query group to compare its call rate, execution load and mean duration. This feed fixture contains two anonymous groups.

![Ranked query groups and supporting measurements](screenshots/queries.png)

The incident walkthrough holds the time window fixed across three synthetic cases.

![Lock contention investigation and alternatives](screenshots/incidents.png)

The partial graph reports the limits of visibility. Session labels apply to one sample.

![Synthetic blocking relationship](screenshots/locks.png)

## Forecast

A simulated spike crosses a heuristic band. The next estimate is a short-horizon aid.

![Commit rate against a robust trend](screenshots/forecast.png)

## Agent health

The synthetic feed shows heartbeat freshness, queue depth, drops and storage status. Try the [outage simulation](https://jiminrolandsong.github.io/DIP/#agents) to explore recovery.

![Agent delivery indicators](screenshots/agents.png)

## Onboarding

The public engine selector is a preview. For actual invitation and registration steps in the local PostgreSQL lab, see [Workspace setup](M25_WORKSPACE.md).

![Connection preview at engine selection](screenshots/onboarding.png)

## Teams

The simulated inventory lets you switch between teams without modifying any installation.

![Simulated database inventory](screenshots/workspace.png)

The access map illustrates the consequences of a grant in the browser.

![Team access simulation](screenshots/access.png)

## Copilot

The local operator dashboard consumes synthetic API replies showing the rule fallback. This image records no model execution.

![DBA Copilot showing changes in commit and rollback rates](screenshots/copilot.png)

The public Advisor simulates the evidence review. [Private external review](M29_BRIEFING.md) requires a configured provider and per-request consent.

![Advisor preview before review](screenshots/advisor.png)

## Labs

The MySQL example compares estimated work and measured round-trip time. No index is created by this page.

![Index experiment with a full scan](screenshots/index.png)

The benchmark view presents [recorded workload totals](M21_BENCHMARKS.md) alongside observer counters.

![Recorded pgbench results](screenshots/benchmarks.png)

## Regenerate the gallery

Run from the repository root with Node 24. Set `CHROMIUM_PATH` to a compatible local Chromium executable to skip the browser download.

```sh
npm ci --prefix web
npm run build --prefix web
npm run demo --prefix web
(cd web && npx playwright install chromium)
node web/screenshots.cjs
node web/check-site.cjs
```

The [generator](../web/screenshots.cjs) uses the [site test fixture](../web/site-fixture.cjs)
and fixed synthetic operator responses. It also renders the [1280 × 640 social card](assets/social-preview.png)
from the overview. Review each capture before publication. Never substitute a signed-in session or a real feed.
