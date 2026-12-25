// The live page of the public site, with scripted readings on two screens.
const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const path = require("node:path");

const FILES = {
  "/": "../worker/index.html",
  "/demo.js": "dist/demo.js",
  "/demo.css": "dist/demo.css",
  "/style.css": "dist/style.css",
};
const point = (i) => [
  585 - 15 * i,
  i > 30 ? 4 : i % 2,
  i > 30 ? 3 : 0,
  i > 30 ? 3.3 : 2 + (i % 3) / 10,
  0,
  i > 30 ? 460 : 2.4,
  i < 2 ? null : i > 34 ? ["lock", "slower"] : i > 30 ? ["volume"] : [],
];
const full = () => ({
  heartbeat: 2,
  agent: ["available", 0, 0, false],
  points: Array.from({ length: 40 }, (_, i) => point(i)),
  schedule: ["contention", 65],
  queries: [
    [2, 3.3, 1500, 460, 3],
    [1, 3.3, 7, 2.1, 0],
  ],
});

async function screen(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  let snapshot = full();
  let reads = 0;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === "https://demo.test" && url.pathname === "/live.json") {
      reads++;
      return snapshot
        ? route.fulfill({ json: snapshot })
        : route.fulfill({ status: 503 });
    }
    const file = url.origin === "https://demo.test" && FILES[url.pathname];
    if (file) return route.fulfill({ path: path.join(__dirname, file) });
    problems.push("Unexpected request " + url.pathname);
    return route.abort();
  });
  const text = async (id, value) =>
    page
      .locator("#" + id)
      .and(page.getByText(value, { exact: true }))
      .waitFor({ timeout: 5000 })
      .catch(async () =>
        assert.equal(await page.locator("#" + id).textContent(), value, id),
      );
  await page.clock.install();
  await page.goto("https://demo.test/");
  for (const [id, value] of [
    ["status", "Live"],
    ["tps", "3.3"],
    ["waits", "3"],
    ["mean", "460"],
    ["signal", "Possible lock contention"],
    ["phase", "Lock contention"],
    ["next", "2 min left"],
    ["collection", "Working"],
  ])
    await text(id, value);
  assert.equal(await page.locator(".live").getAttribute("data-tone"), "lock");
  assert.equal(await page.locator(".ranking li").count(), 2);
  assert.match(
    await page.locator(".ranking li").first().innerText(),
    /Query 2[\s\S]*100%[\s\S]*3 lock waits/,
  );
  // Looking back changes the numbers but not the current diagnosis.
  const scope = page.getByRole("slider");
  await scope.press("Home");
  await text("waits", "0");
  await text("signal", "Possible lock contention");
  await scope.press("End");
  await text("waits", "3");
  await scope.blur();
  await page.getByRole("button", { name: /Mean statement/ }).click();
  await page
    .getByRole("slider", { name: /^Mean statement/ })
    .waitFor({ timeout: 5000 });
  // A hidden tab costs no requests. Coming back refreshes at once.
  const show = (hidden) =>
    page.evaluate((value) => {
      Object.defineProperty(document, "hidden", { configurable: true, value });
      document.dispatchEvent(new Event("visibilitychange"));
    }, hidden);
  await show(true);
  await page.clock.fastForward(600000);
  assert.equal(reads, 1);
  await show(false);
  await page.clock.fastForward(1);
  await text("status", "Live");
  await page.waitForFunction(() => true);
  assert.equal(reads, 2);
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  if (process.env.DIP_SCREENSHOT_DIR)
    await page.screenshot({
      path: path.join(process.env.DIP_SCREENSHOT_DIR, `site-${width}.png`),
      fullPage: true,
    });
  for (const [data, status, mean] of [
    [{ heartbeat: 2, points: [[46, 7, 0, 1, 0, 1, []]] }, "Stale sample", "—"],
    [
      { heartbeat: 3, points: [[6, null, null, null, null, null, null]] },
      "Activity unavailable",
      "—",
    ],
    [
      { heartbeat: 3, points: [[6, null, null, 2, 0, null, null]] },
      "Live, limited access",
      "—",
    ],
    [null, "Connection lost", "—"],
    [{ heartbeat: null, points: [] }, "Waiting for samples", "—"],
  ]) {
    // An older gateway sends no ranking. The page must still work.
    snapshot = data && { agent: null, schedule: null, ...data };
    await page.clock.fastForward(15100);
    await text("status", status);
    await text("active", "—");
    await text("mean", mean);
    assert.equal(await page.locator(".ranking li").count(), 0);
  }
  assert.deepEqual(problems, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    await Promise.all([360, 1280].map((width) => screen(browser, width)));
    console.log("Verified the public site at 360 and 1280 px");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
