const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const path = require("node:path");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    for (const width of [360, 1280]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      let snapshot = {
        heartbeat: 2,
        agent: ["available", 0, 0, false],
        points: Array.from({ length: 40 }, (_, i) => [
          585 - 15 * i,
          i > 30 ? 4 : i % 2,
          i > 30 ? 3 : 0,
          i > 30 ? 3.3 : 2 + (i % 3) / 10,
          0,
          i > 30 ? 460 : 2.4,
          i < 2 ? null : i > 34 ? ["lock", "slower"] : i > 30 ? ["volume"] : [],
        ]),
        schedule: ["contention", 65],
      };
      let reads = 0;
      await page.route("https://demo.test/**", (route) => {
        const url = new URL(route.request().url());
        if (url.pathname === "/live.json") {
          reads++;
          return snapshot
            ? route.fulfill({ json: snapshot })
            : route.fulfill({ status: 503 });
        }
        const file = {
          "/": "index.html",
          "/live.js": "live.js",
          "/live.css": "live.css",
        }[url.pathname];
        return file
          ? route.fulfill({ path: path.join(__dirname, "../dip/live", file) })
          : route.abort();
      });
      await page.clock.install();
      await page.goto("https://demo.test/");
      await page.getByText("Live", { exact: true }).waitFor({ timeout: 5000 });
      assert.equal(await page.locator("#rate rect").count(), 40);
      assert.equal(await page.locator("#sessions rect").count(), 80);
      assert.equal(await page.locator("#strip rect").count(), 38);
      for (const [id, text] of [
        ["tps", "3.3"],
        ["waits", "3"],
        ["mean", "460 ms"],
        ["signal", "Possible lock contention"],
        ["phase", "Lock contention"],
        ["next", "Planned for 2 more min"],
        ["collection", "Working"],
      ])
        assert.equal(await page.locator("#" + id).textContent(), text);
      // A hidden tab costs no requests. Coming back refreshes at once.
      const show = (hidden) =>
        page.evaluate((value) => {
          Object.defineProperty(document, "hidden", {
            configurable: true,
            value,
          });
          document.dispatchEvent(new Event("visibilitychange"));
        }, hidden);
      await show(true);
      await page.clock.fastForward(600000);
      assert.equal(reads, 1);
      await show(false);
      await page.clock.fastForward(1);
      await page.getByText("Live", { exact: true }).waitFor();
      assert.equal(reads, 2);
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (process.env.DIP_SCREENSHOT_DIR)
        await page.screenshot({
          path: path.join(
            process.env.DIP_SCREENSHOT_DIR,
            "dip-" + width + ".png",
          ),
          fullPage: true,
        });
      snapshot = {
        ...snapshot,
        clock: "relative",
        points: snapshot.points.map((p) => [...p.slice(0, 6), null]),
      };
      await page.clock.fastForward(15100);
      await page
        .getByText("Live rates are available")
        .waitFor({ timeout: 5000 });
      assert.match(
        await page.locator("#reason").innerText(),
        /needs six steady minutes/,
      );
      snapshot = {
        ...snapshot,
        quiet: 1,
        points: [[2, 0, 0, 1, 0, null, null]],
      };
      await page.clock.fastForward(15100);
      await page
        .getByText("No completed statements", { exact: true })
        .waitFor({ timeout: 5000 });
      assert.equal(
        await page.locator("#mean").textContent(),
        "No completed statements",
      );
      for (const [data, status] of [
        [{ heartbeat: 2, points: [[46, 7, 0, 1, 0, 1, []]] }, "Stale sample"],
        [
          { heartbeat: 3, points: [[6, null, null, null, null, null, null]] },
          "Activity unavailable",
        ],
        [
          { heartbeat: 3, points: [[6, null, null, 2, 0, null, null]] },
          "Live, limited access",
        ],
        [null, "Connection lost"],
        [{ heartbeat: null, points: [] }, "Waiting for samples"],
      ]) {
        snapshot = data && { agent: null, schedule: null, ...data };
        await page.clock.fastForward(15100);
        await page
          .locator("#status")
          .and(page.getByText(status, { exact: true }))
          .waitFor({ timeout: 5000 });
        assert.equal(await page.locator("#active").textContent(), "—");
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
