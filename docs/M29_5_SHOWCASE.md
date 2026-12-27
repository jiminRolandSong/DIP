# M29.5 · Public feature tour

The public navigation has five collapsible groups. On a phone, open
**All pages** to browse the groups or scroll through the quick links.
**Settings** changes appearance and desktop sidebar density in memory.
Reload to reset. The private Workspace remains separate.

## A guided investigation

1. Open **Overview** on the hosted build. Compare the four plots, then
   open **Query performance** and rank the latest minute by execution
   load, mean time or call rate. Select a group for its evidence.
2. Open **Sample history** to filter waiting or incomplete observations.
   Look at **Incident replay** for retained 24-interval windows from
   the live incident log. The feed may have no retained incident.
3. Switch to **Simulation** or go directly to `#health`. This fixed
   checkout scenario has different data from the live database.
   Move the time slider between Before, During and After. Inspect the
   transaction in **Sessions** and compare the restricted view.
4. Open **Locks & blocking** at 12:02 UTC. A transaction idle for 105 s
   directly blocks three visible clients. Local labels expire after each
   snapshot. Follow the comparison link to `#replay/example`.
   The six earlier intervals average 320 TPS. Four affected intervals
   average 42 TPS. Two clear samples confirm recovery. Overlap alone
   cannot establish causality.
5. Follow **AI Advisor**. Simulate consent, inspect the fixed response
   and reset it. No provider is contacted. In **Weekly reports**, select
   day four to return to the example incident. The seven displayed
   missing slots are fictional and independent of staging trials.
6. Try acknowledgement, filtering and muting in **Notification center**.
   Compare the last reported queue state in **Agents** with its simulated
   outage. The separate **Outage replay** lab keeps its old `#agents`
   bookmark. **Databases** and **Team access** retain their existing
   walkthroughs. No credentials are accepted by the new views.

## Data and release boundaries

| Surface | Hosted source | Offline alternative |
|---|---|---|
| Overview | Existing synthetic live feed | Omitted |
| Query performance, Sample history, Agents | Same bounded reading | Fixed simulations |
| Incidents, Forecast, Databases | Existing live views | Existing examples |
| Incident replay | Complete windows retained by the gateway | Checkout simulation |
| Database health, Sessions, Locks & blocking | Browser simulation | Same |
| AI Advisor, Weekly reports, Notification center | Browser simulation | Same |
| Labs | Recorded benchmark and index results, simulated outage | Same |

Hash navigation uses the existing React bundle. No new public API,
SQL, browser storage, Worker binding, private route or background job.
The offline build uses the existing policy with outbound connections
disabled. A simulated control never operates an actual deployment.
A weekly rollup in a private store still requires M29 support.

Run the browser and Worker checks in [M29](M29_BRIEFING.md) after
installing the locked dependencies. Run `uv run python -m lab.public_release`
to package the offline build after the dashboard check. Uploading the
walkthrough and deploying Worker assets are separate release decisions.
For a public Worker update, verify the merged main commit and its CI,
the current configuration and a rollback version. Keep ingress secrets
and bindings intact. Check the page, feed, asset policy and agent
delivery after an approved update. Do not restart a workload to test UI.
