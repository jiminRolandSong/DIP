const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
async function check() {
  const key = process.env.DIP_TEST_KEY;
  delete process.env.DIP_TEST_KEY;
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 375, height: 812 },
      ignoreHTTPSErrors: true,
    });
    page.setDefaultTimeout(10000);
    page.on("response", (r) =>
      console.log(r.status(), new URL(r.url()).pathname),
    );
    await page.goto("https://localhost:8443/");
    await page.getByLabel("Dashboard access key").fill(key);
    await page.getByRole("button", { name: /Open dashboard/ }).click();
    await page.getByText("● Ready").waitFor();
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    const live = page.getByText(/Live · 15s/);
    const snapshot = await live.innerText();
    await page.waitForFunction(
      (previous) => !document.body.innerText.includes(previous),
      snapshot,
      { timeout: 24000 },
    );
    await page.getByRole("button", { name: "Pause live" }).click();
    await page.getByRole("button", { name: "Go live" }).waitFor();
    const last = () =>
      page.evaluate(async () => {
        const res = await fetch("/api/v1/health");
        return (await res.json()).freshness.transactions.last_success;
      });
    const first = await last();
    assert.ok(first);
    await page.waitForFunction(
      async (t) => {
        const response = await fetch("/api/v1/health");
        return (await response.json()).freshness.transactions.last_success > t;
      },
      first,
      { timeout: 30000, polling: 2000 },
    );
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.getByLabel("Dashboard access key").waitFor();
    assert.equal(
      await page.evaluate(async () => (await fetch("/api/v1/metrics")).status),
      401,
    );
    console.log(
      "Mobile HTTPS, authenticated dashboard, advancing samples and logout verified",
    );
  } finally {
    await browser.close();
  }
}
check().catch((e) => {
  console.error(e.name, "portal smoke test failed");
  process.exitCode = 1;
});
