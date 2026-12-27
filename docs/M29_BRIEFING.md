# M29 · Evidence, weekly reports and consent

## What the operator sees

Open **Weekly report** on a private database card or select an incident
in the [notification center](M28_REPLAY.md). The evidence guide shows
what was measured, an alternative explanation, a limitation and a
suggested check. Links point to the relevant day or replay sample.
Reading either page or its JSON representation makes no AI request.
Viewers can inspect reports. Only the workspace owner can send evidence.

The weekly report is generated on demand. No job runs, no message is
sent and no report is stored. GET `/weekly/{source}` and
`/api/v2/installations/{source}/weekly` use the current authorized
installation revision. Revoked, absent and other organizations' sources
are unavailable. Seven rolling UTC intervals begin at the first slot
strictly inside seven days of retention. The last omits the current
slot and two preceding slots to allow 30 seconds after interval close.
This yields 40,317 eligible slots, distinct from the bounded trial's
40,320 final slots. The end is exclusive.

- Coverage includes unsuccessful polls. Available, unavailable and missing
  counts remain distinct. New installations may have less than a week.
- Each row links to the health hour ending on its last eligible slot.
  Peak connections use observed values. Lock counts include only
  database-wide samples and show the denominator. Hidden activity stays
  unknown. The evidence links highlight the largest availability shortfall
  and the day with most observed contended samples.
- Incident counts use opening time, with current recovery outcomes for
  those openings. A policy disablement does not count as recovery.
- Incident explanations reuse M28 comparable TPS and full visibility
  waiter evidence. Missing evidence never establishes a cause.

## Optional external review

Disabled by default. There is no M29 local model, public model endpoint,
custom base URL, automatic review or scheduled delivery. Existing earlier
copilot and offline demonstrations keep their own boundaries.

After separate cost and security approval, the operator can select one
provider on the private Workspace server. Set `DIP_AI_PROVIDER` to
`openai` (gpt-4.1-mini, api.openai.com) or `gemini` (gemini-2.5-flash,
generativelanguage.googleapis.com). The local launcher forwards
`DIP_AI_KEY_FILE`, an absolute path to a private provider key file outside
the repository. A hosted Workspace can instead use the server secret
`DIP_AI_KEY`. Never put the key in a browser, Agent, public Worker, chat,
command argument or repository. Remove the provider setting to disable.
A configured service credential is shared across authorized owners in
that deployment. Set provider-side spending limits before enabling it.
Verify model availability and provider retention terms separately.

1. The owner expands **Optional AI review**. Inspect the destination,
   model and entire prompt. Only fixed text, aggregate counts and a
   percentage where supported are included. Requests also carry provider
   authentication, generation settings and ordinary network metadata.
2. Check the consent box and submit once. Refreshing a report, opening
   a link or accepting an earlier request never authorizes another send.
   A changed prompt, lost access, provider switch or expired preview
   requires a new preview. The five-minute ticket is single-use.
3. The API selects a next check and a numbered supporting observation.
   DIP renders verified sentences only. The selection is guidance.
   The provider cannot write a diagnosis, supply SQL or execute actions.
   Provider failure or an invalid choice returns the rules-based check.
   No automatic retry. Even a failed call may incur provider charges.

See [ADR 0033](adr/0033-consented-review.md) for limits. The weekly
aggregate function is included in the optional empty-store personal
bootstrap. Existing stores without the function return 404 for weekly
reports until a separately reviewed upgrade. Never rerun bootstrap on
an existing store. No change to the managed migration chain.

## Public overview

The Worker uses the existing ten-minute synthetic feed. Compare transactions
per second (commits plus rollbacks), mean statement time, active sessions
and lock waits. Pick 2, 5 or 10 minutes, expand a panel, or hover and use
arrow keys to inspect the same sample across panels. Peaks cover the
selected range. The current diagnosis and query ranking keep their own
evaluation windows. Chart colors identify metrics. The strip below each
plot shows findings, with breaks for missing history. The layout uses
DIP's own React components and SVG. It adds no Grafana dependency,
outbound calls, private telemetry or public routes.

## Verification

Use disposable synthetic labs only. Provider tests replace HTTPS with a
mock. No live API key or model download is needed.

```sh
uv run pytest -q tests/test_briefing.py tests/test_replay.py
uv run python -m lab.check_personal
bash lab/check-managed.sh workspace
npm ci --prefix web
npm ci --prefix worker
bash lab/dashboard.sh
node web/check-site.cjs
npm run check --prefix worker
npm test --prefix worker
npm run test:live --prefix worker
```

Browser checks require Playwright Chromium or CHROMIUM_PATH. Worker build
uses the template dry run. Merging code does not authorize deployment.
