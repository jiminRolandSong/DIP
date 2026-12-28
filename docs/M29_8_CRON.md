# M29.8 · Public staging gauges

[ADR 0036](adr/0036-scheduled-public-gauges.md) covers only the scheduled
Worker `dip-platform-metrics`. Never deploy the ingress config for this job.

## Check locally

After installing the locked web and worker dependencies and syncing Python,
run the following in the repository root.

```sh
npm run check --prefix worker
npm test --prefix worker
cd worker
node_modules/.bin/wrangler deploy --dry-run --config wrangler.platform.template.jsonc
```

## Provision and verify

Keep the account-specific numeric instance as the text variable
`DIP_OTLP_INSTANCE`. Under Settings → Variables and Secrets, add a Secret
named `DIP_OTLP_TOKEN` with only the raw Grafana Cloud metrics write token.
Deploy that change to this Worker only. Never paste a header, encoded pair
or token into chat. With no token the handler exits before either request.
Allow up to 15 minutes for a new trigger to propagate.

In Grafana Platform Health select staging and the last 15 minutes. Check
for two distinct recent timestamps for `dip_feed_success{environment="staging"}`.
A value of one indicates a valid public response. Check sample age and
heartbeat age separately to detect stale collection. Queue depth, dropped
samples, storage error and probe duration complete the seven gauges.
Absent agent or observation data stays absent. Invalid feeds emit only
a zero success gauge. A rejected export may leave a gap. Check Worker
errors and token scope before assuming the database is down.

Railway resource and disk metrics, Supabase size and billing panels still
require separate inputs. Do not overlap senders for the same gauges.
One minute adds 1,440 scheduled executions per day and at most as many
ingress requests plus up to seven points per minute. Check shared usage
and included allowances periodically. There is no automatic billing cutoff.
To suspend, remove only this Worker's one cron trigger and verify no new
samples after propagation. Leave the ingress and trial schedules untouched.
