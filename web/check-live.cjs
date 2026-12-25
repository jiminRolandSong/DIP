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
        points: Array.from({ length: 40 }, (_, i) => [
          585 - 15 * i,
          3 + ((i * 11) % 17),
          i % 3,
        ]),
      };
      await page.route("https://demo.test/**", (route) => {
        const url = new URL(route.request().url());
        if (url.pathname === "/live.json") {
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
      assert.equal(await page.locator("rect").count(), 80);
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
      for (const [data, status] of [
        [{ heartbeat: 2, points: [[46, 7, 0]] }, "Stale sample"],
        [{ heartbeat: 3, points: [[6, null, null]] }, "Activity unavailable"],
        [null, "Connection lost"],
        [{ heartbeat: null, points: [] }, "Waiting for samples"],
      ]) {
        snapshot = data;
        await page.clock.fastForward(5100);
        await page
          .getByText(status, { exact: true })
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
