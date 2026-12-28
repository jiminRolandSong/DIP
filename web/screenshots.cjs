const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const full = require("./site-fixture.cjs");
const out = path.resolve(__dirname, "../docs/screenshots");
const assets = path.resolve(out, "../assets");
const origin = "https://dip.test";
const pages = {
  overview: "live",
  queries: "queries",
  incidents: "incidents/example",
  forecast: "forecast/example",
  agents: "delivery",
  onboarding: "connect",
  workspace: "workspace/example",
  access: "access",
  index: "index",
  benchmarks: "benchmarks",
  locks: "locks",
  advisor: "advisor/example",
  copilot: "",
};
// Synthetic HTTP replies for the local operator app. No model or database.
function api(url) {
  const end = "2026-01-01T12:00:00Z";
  const families = [
    "transactions",
    "activity",
    "statements",
    "wait_attribution",
  ];
  const byFamily = (v) => Object.fromEntries(families.map((k) => [k, v]));
  const start = url.searchParams.get("from");
  const page = { start, end, next_cursor: null };
  const group_id = "00000001";
  switch (url.pathname.slice(8)) {
    case "health":
      return {
        multi_engine: true,
        targets: ["primary", "mysql"],
        ready: true,
        repository: "available",
        target: "available",
        capabilities: {
          ...byFamily("available"),
          scope: "database",
          engine: "postgresql",
        },
        freshness: byFamily({ stale: false, last_success: end }),
      };
    case "copilot":
      return {
        source: "rules",
        message:
          "Commits moved from 12.000/s to 36.000/s over one minute. Peak 36.000/s. Rollbacks moved from 0.000/s to 0.000/s over one minute. Peak 0.000/s.",
        end,
        samples: ["1", "2", "3", "4", "5"],
      };
    case "metrics": {
      const n = (Date.parse(end) - Date.parse(start)) / 15000 + 1;
      return {
        ...page,
        expected_slots: n,
        available_slots: n,
        items: Array.from({ length: n }, (_, i) => ({
          slot_utc: new Date(Date.parse(start) + 15000 * i).toISOString(),
          quality: byFamily("available"),
          commits_per_s:
            i < n - 5 ? 10 + (i % 5) : [12, 18, 26, 30, 36][i - n + 5],
          rollbacks_per_s: 0,
          active_count: 3,
          lock_wait_count: 0,
        })),
      };
    }
    case "queries":
      return {
        ...page,
        excluded_groups: 0,
        items: [
          {
            group_id,
            calls: 1650,
            calls_per_s: 27.5,
            execution_ms: 13200,
            mean_ms: 8,
            comparison: { change_ms_per_s: 120 },
          },
        ],
      };
    case "findings":
      return {
        ...page,
        items: [
          {
            id: "1",
            end_at: end,
            result: { status: "matched" },
            findings: [{ id: "1", group_id, rule_code: "volume" }],
          },
        ],
      };
  }
}
async function capture(browser, name, hash) {
  const local = name === "copilot";
  const page = await browser.newPage({
    viewport: { width: 1920, height: 1080 },
    colorScheme: "dark",
    serviceWorkers: "block",
  });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const files = local
    ? {
        "/": "../dip/static/index.html",
        "/dashboard.js": "../dip/static/dashboard.js",
        "/style.css": "../dip/static/style.css",
      }
    : {
        "/": "../worker/index.html",
        "/demo.js": "dist/demo.js",
        "/style.css": "dist/style.css",
        "/demo.css": "dist/demo.css",
      };
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET") {
      if (Object.hasOwn(files, url.pathname))
        return route.fulfill({
          path: path.resolve(__dirname, files[url.pathname]),
        });
      const json = local
        ? api(url)
        : url.pathname === "/live.json"
          ? full()
          : null;
      if (json) return route.fulfill({ json });
    }
    errors.push("Unexpected request");
    return route.abort();
  });
  await page.clock.setFixedTime(new Date("2026-01-01T12:00:05Z"));
  await page.goto(origin + "/#" + hash);
  await page.locator("h1").first().waitFor();
  if (name === "overview")
    await page
      .locator("#signal")
      .getByText("Possible lock contention")
      .waitFor();
  if (name === "onboarding") await page.locator(".go").first().click();
  if (local) {
    await page.getByText("DBA Copilot · Live rates").click();
    await page.getByRole("button", { name: "What changed?" }).click();
    await page.getByText(/Rule fallback/).waitFor();
  }
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
  const text = await page.locator("body").innerText();
  assert.doesNotMatch(
    text,
    /SAMPLE-TOKEN|PRIVATE_CANARY|Bearer |postgres(ql)?:\/\/|glc_|Loading…|Checking collector…/i,
  );
  assert.deepEqual(errors, []);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  console.log(name, await page.locator("h1").first().innerText());
  await page.screenshot({
    path: path.join(out, name + ".png"),
    animations: "disabled",
  });
  await page.close();
}
async function card(browser) {
  const p = await browser.newPage({ viewport: { width: 1280, height: 640 } });
  const image = fs
    .readFileSync(path.join(out, "overview.png"))
    .toString("base64");
  await p.setContent(`<style>
 body{background:radial-gradient(ellipse at 85% 10%,#183454,#09101d 65%);color:#f2f7ff;margin:0;font:24px Arial,sans-serif}
 section{margin:92px 0 0 46px}strong{font:bold 135px Arial;letter-spacing:-9px}b{color:#60e6cc;font:bold 16px monospace;letter-spacing:2px}
 h1{font-size:42px;letter-spacing:-1.6px;line-height:1.13;margin:24px 0}
 img{position:absolute;left:411px;top:87px;width:827px;border:1px solid #46617f;border-radius:15px;box-shadow:0 26px 70px #0009}
 p{color:#aac2db;font-size:21px;line-height:1.6}
 </style><section><b>POSTGRESQL &nbsp; / &nbsp; MYSQL</b><div><strong>DIP</strong></div>
 <h1>Database<br>observability<br>with evidence.</h1><p>Trace a spike from query load<br>to the samples behind it.</p></section>
 <img src="data:image/png;base64,${image}">`);
  await p.locator("img").evaluate((el) => el.decode());
  await p.screenshot({ path: path.join(assets, "social-preview.png") });
}
(async () => {
  for (const folder of [out, assets]) fs.mkdirSync(folder, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    for (const [name, hash] of Object.entries(pages))
      await capture(browser, name, hash);
    await card(browser);
  } finally {
    await browser.close();
  }
})();
