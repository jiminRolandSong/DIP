// Live page through the built Worker and the Python gateway, on two screens.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import {
  HOST,
  freePort,
  heartbeat,
  newKey,
  newToken,
  post,
  python,
  sample,
  tunnel,
  worker,
} from "./harness.mjs";

const require = createRequire(new URL("../../web/", import.meta.url));
const { chromium } = require("@playwright/test");

const [key, token, port] = [newKey("k1"), newToken(), await freePort()];
const gateway = await python(port, [key], token, "--warm", "--measured");
const edge = await worker(tunnel(port), key, 10000);
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  // Every request is answered below. Never contact the example host.
  args: ["--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"],
});
try {
  for (const [path, body] of [
    ["heartbeat", heartbeat()],
    [
      "samples",
      JSON.stringify({
        ...JSON.parse(sample(7)),
        health: {
          connections: 13,
          max_connections: 100,
          hits: 8,
          reads: 1,
          deadlocks: 0,
          temp_files: 0,
          temp_bytes: 0,
          size_error: "denied",
        },
        sessions: "restricted",
      }),
    ],
  ]) {
    const response = await edge.fetch(
      "/api/v2/agent/" + path,
      post(token, body),
    );
    assert.equal(response.status, 201);
  }
  const pages = [];
  for (const width of [360, 1280]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => {
      if (message.text().includes("Content Security Policy"))
        problems.push(message.text());
    });
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      assert.equal(url.host, HOST); // The page loads nothing from elsewhere.
      const answer = await edge.fetch(url.pathname + url.search);
      await route.fulfill({
        status: answer.status,
        headers: Object.fromEntries(answer.headers),
        body: Buffer.from(await answer.arrayBuffer()),
      });
    });
    await page.goto(`https://${HOST}/`);
    const status = page.locator("#status");
    await status
      .and(page.getByText("Live", { exact: true }))
      .waitFor({ timeout: 5000 });
    assert.equal(await page.locator("#active").textContent(), "7");
    assert.equal(await page.getByRole("slider").count(), 4);
    await page.getByRole("button", { name: "2m", exact: true }).click();
    const plot = page.getByRole("slider", {
      name: "Transactions over the last 2 minutes",
    });
    await plot.press("Home");
    await page.getByRole("button", { name: "Expand Transactions" }).click();
    assert.equal(await page.getByRole("slider").count(), 1);
    await page.getByRole("button", { name: "Show all panels" }).click();
    await page.getByRole("button", { name: "10m", exact: true }).click();
    assert.equal(await page.getByRole("slider").count(), 4);
    await page.evaluate(() => window.scrollTo(0, 0));
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    if (process.env.DIP_SCREENSHOT_DIR)
      await page.screenshot({
        path: `${process.env.DIP_SCREENSHOT_DIR}/ingress-${width}.png`,
        fullPage: true,
      });
    await page
      .getByRole("link", { name: "Database health", exact: true })
      .click();
    await page.getByText(/Database size .*denied/).waitFor({ timeout: 5000 });
    await page.getByRole("link", { name: "Sessions", exact: true }).click();
    await page
      .getByText(/Session evidence unavailable · restricted/)
      .waitFor({ timeout: 5000 });
    // The same document holds the examples. They need no further request.
    await page.getByRole("link", { name: "Databases", exact: true }).click();
    await page.getByRole("link", { name: "Simulation", exact: true }).click();
    await page.getByRole("heading", { name: "Alert inbox" }).waitFor();
    await page.getByRole("link", { name: "Overview", exact: true }).click();
    await status
      .and(page.getByText("Live", { exact: true }))
      .waitFor({ timeout: 5000 });
    pages.push([page, problems]);
  }
  await gateway.stop();
  for (const [page, problems] of pages) {
    await page
      .locator("#status")
      .and(page.getByText("Connection lost", { exact: true }))
      .waitFor({ timeout: 25000 });
    assert.equal(await page.locator("#active").textContent(), "—");
    assert.deepEqual(problems, []);
  }
  console.log("Verified the live page through the Worker at 360 and 1280 px");
} finally {
  await browser.close();
  await edge.stop();
  await gateway.stop();
}
