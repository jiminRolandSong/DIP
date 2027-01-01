const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("@playwright/test");
const root = path.join(__dirname, "../homepage/public");
const types = {
  "/": "text/html",
  "/home.js": "text/javascript",
  "/home.css": "text/css",
};
const origin = "https://dipcloud.dev";
const headers = Object.fromEntries(
  fs
    .readFileSync(path.join(root, "_headers"), "utf8")
    .trim()
    .split("\n")
    .slice(1)
    .map((line) => {
      const i = line.indexOf(":");
      return [line.slice(0, i).trim(), line.slice(i + 1).trim()];
    }),
);
assert.match(headers["Content-Security-Policy"], /connect-src 'none'/);
assert.equal(headers["Referrer-Policy"], "no-referrer");
assert.deepEqual(fs.readdirSync(root).sort(), [
  "_headers",
  "home.css",
  "home.js",
  "index.html",
]);
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.DIP_TEST_CHROMIUM,
  });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (
        url.origin !== origin ||
        !Object.hasOwn(types, url.pathname) ||
        url.search
      ) {
        errors.push(url.href);
        return route.abort();
      }
      return route.fulfill({
        path: path.join(
          root,
          url.pathname === "/" ? "index.html" : url.pathname,
        ),
        headers,
        contentType: types[url.pathname] + "; charset=utf-8",
      });
    });
    for (const width of [320, 390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(origin);
      assert.equal(await page.locator("form,input,iframe").count(), 0);
      assert.deepEqual(
        await page
          .locator('a[href^="https:"]')
          .evaluateAll((links) => links.map((a) => a.href)),
        ["https://dip-ingress.dip-staging-741e6515.workers.dev/"],
      );
      for (const lang of ["ko", "en"]) {
        assert.equal(await page.locator("html").getAttribute("lang"), lang);
        if (process.env.DIP_TEST_SHOTS)
          await page.screenshot({
            path: path.join(process.env.DIP_TEST_SHOTS, lang + width + ".png"),
            fullPage: true,
          });
        for (const [index, peak] of ["486", "12", "304"].entries()) {
          await page.locator(".switch button").nth(index).click();
          assert.equal(await page.locator("#peak").innerText(), peak);
          assert.equal(await page.locator('[aria-pressed="true"]').count(), 1);
          assert.ok(
            await page.evaluate(
              () => document.documentElement.scrollWidth <= innerWidth,
            ),
          );
        }
        await page.locator(".switch button").first().click();
        await page.locator("#lang").click();
      }
      await page.locator("nav a[href='#beta']").click();
      assert.equal(new URL(page.url()).hash, "#beta");
    }
    assert.deepEqual(errors, []);
    console.log("Homepage passed in two languages on five screens");
  } finally {
    await browser.close();
  }
})();
