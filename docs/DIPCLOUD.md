# DIP Cloud release checks

[ADR 0042](adr/0042-dipcloud-origins.md) separates two independent releases.
An active edge certificate alone does not show that an application is reachable.

## Homepage

Run from the repository root with Node 24 and Chromium.

```sh
npm ci --prefix web
npm ci --prefix worker
(cd web && npx playwright install chromium)
node web/check-home.cjs
WRANGLER_SEND_METRICS=false worker/node_modules/.bin/wrangler deploy --dry-run --config homepage/wrangler.template.jsonc
```

The browser intercepts requests locally. Check both languages at five widths,
the three chart controls and the demo URL. The template has no custom domains,
preview URLs, workers.dev endpoint, bindings or schedules.

After explicit deployment and DNS approval, check for conflicting records
and confirm no incremental charge. Attach only dipcloud.dev to the dedicated
assets Worker. Verify HTTPS, CSP, no cookies, no automatic external requests
and 404 responses for private paths. Leave signup closed. On failure restore
the previous asset version or detach only the newly approved homepage route
under the approved rollback plan. Preserve the demo and all trial resources.

## Private Workspace

Keep app.dipcloud.dev unbound until separately approved. Review a dedicated
store, credentials, host-only sessions, access controls and total monthly
cost including domain renewal against the $15 cap. Verify that demo credentials
and other tenants cannot access private observations. Follow the
[private beta gates](M29_14_PRIVATE_BETA.md) and
[Windows acceptance procedure](M29_13_WINDOWS.md#m2916--first-owner-acceptance).

Build an unsigned candidate outside the checkout with the pinned toolchain.

```sh
uv run python -m installer.build app.dipcloud.dev /tmp/DIP-Setup.exe
sha256sum /tmp/DIP-Setup.exe
```

Keep it offline. Recheck the embedded host, publisher and final digest after
separately approved signing. Do not enable enrollment or distribute a candidate
on the strength of an unsigned build or a loopback rehearsal.
