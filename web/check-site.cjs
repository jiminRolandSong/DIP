// The live pages of the public site, with scripted readings on three screens.
const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const path = require("node:path");

const FILES = {
  "/": "../worker/index.html",
  "/demo.js": "dist/demo.js",
  "/demo.css": "dist/demo.css",
  "/style.css": "dist/style.css",
};
const full = require("./site-fixture.cjs");

/** The log, the forecast and the agent page show the same reading. */
async function livePages(page, width) {
  const shot = async (name) => {
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      name + " overflows",
    );
    if (process.env.DIP_SCREENSHOT_DIR)
      await page.screenshot({
        path: path.join(
          process.env.DIP_SCREENSHOT_DIR,
          `site-${name}-${width}.png`,
        ),
        fullPage: true,
      });
  };
  const open = (name) =>
    page.getByRole("link", { name, exact: true }).first().click();
  const title = (name) =>
    page.getByRole("heading", { level: 1, name, exact: true }).waitFor();
  for (const [name, expected] of [
    ["Database health", "denied"],
    ["Sessions", "65 s"],
    ["Locks & blocking", "S1 → S2"],
    ["AI Advisor", "-79%"],
    ["Weekly reports", "waiters in 3 of 17"],
    ["Notification center", "Contact resumed"],
  ]) {
    await open(name);
    await title(name);
    const content = await page.locator(".explore").innerText();
    assert.ok(content.includes(expected), content);
    if (name === "Locks & blocking")
      assert.match(content, /Limited visibility[\s\S]*Partial graph/);
    await shot(name.split(" ")[0]);
  }
  await open("Query performance");
  await title("Query performance");
  await page.getByRole("button", { name: "Mean time" }).click();
  assert.match(await page.locator(".readings").innerText(), /460 ms/);
  await shot("queries");
  await open("Incident replay");
  await title("Incident replay");
  await page.getByRole("link", { name: "Recorded windows" }).waitFor();
  await page.getByRole("button", { name: /Query 1 ·/ }).click();
  assert.match(await page.locator(".comparison").innerText(), /9\.4/);
  await shot("recorded");
  await open("Sample history");
  await title("Sample history");
  await page.getByRole("button", { name: "Lock waits", exact: true }).click();
  assert.equal(await page.locator("tbody tr").count(), 9);
  await shot("history");
  await open("Agents");
  await title("Agents");
  await page.getByRole("button", { name: "Local queue" }).click();
  await page
    .getByText("No pending samples or storage error reported.")
    .waitFor();
  await shot("delivery");
  await open("Incidents");
  await title("Possible lock contention");
  const entries = page.locator(".log li");
  await entries.nth(2).waitFor();
  assert.equal(await entries.count(), 3);
  assert.match(await entries.first().innerText(), /9\.1 → 460 ms[\s\S]*Now/);
  await entries.nth(2).getByRole("button").click();
  assert.match(
    await page.locator(".detail").innerText(),
    /More calls, same speed[\s\S]*×3\.0[\s\S]*0 of 4/,
  );
  // The measured six minutes follow the chosen entry.
  assert.match(await page.locator(".comparison").innerText(), /3\.1\s+9\.4/);
  await page.getByRole("button", { name: /Call rate/ }).click();
  const interval = page.getByRole("slider", { name: "Call rate sample" });
  await interval.press("Home");
  assert.equal(await interval.getAttribute("aria-valuenow"), "1");
  await interval.press("End");
  await page.locator(".readout", { hasText: "9.6 calls/s" }).waitFor();
  await page.getByText("Inspect 24 intervals").click();
  assert.equal(await page.locator(".comparison .scroll tbody tr").count(), 24);
  await shot("incident-volume");
  await entries.nth(1).getByRole("button").click();
  await page.getByText("kept for the newest incidents only").waitFor();
  assert.equal(await page.locator(".comparison").count(), 0);
  await entries.first().getByRole("button").click();
  await page.locator(".comparison").waitFor();
  await shot("incidents");
  await open("Fixed example");
  await title("Why did execution time rise?");
  await open("Live data");
  await title("Possible lock contention");
  await open("Forecast");
  await title("Within the trend"); // Nine slots after the step.
  assert.ok((await page.locator(".forecast .dot").count()) > 1);
  assert.equal(await page.locator(".forecast path.ahead").count(), 1);
  await shot("forecast");
  await open("Databases");
  await title("The agent is reporting");
  await page.getByText("17 of 19 samples recovered").waitFor();
  assert.equal(
    await page.locator('.delivery [data-state="Missing"]').count(),
    0,
  );
  await shot("agent");
  await open("Connect your database");
  for (const step of ["account", "engine", "sql", "agent"]) {
    await shot("connect-" + step);
    await page.getByRole("button", { name: "Continue", exact: true }).click();
  }
  await page.clock.fastForward(3000);
  await title("Connect your database");
  await page.getByRole("heading", { name: "Connected", exact: true }).waitFor();
  await shot("connect-done");
  await page.getByRole("link", { name: "Open the demo database" }).click();
  await page.locator("#status").waitFor();
}

async function screen(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: width > 2000 ? 1262 : 900 },
  });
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
  assert.equal(await page.getByRole("slider").count(), 4);
  const scope = page.getByRole("slider", { name: /^Transactions/ });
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
  await page.getByRole("button", { name: "Show all panels" }).click();
  await page.getByRole("button", { name: "5m", exact: true }).click();
  assert.equal(
    await page.locator("#scope-tps").getAttribute("aria-valuemax"),
    "19",
  );
  await page.getByRole("button", { name: "10m", exact: true }).click();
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
  // The content fills a wide window.
  const box = await page.locator("main").boundingBox();
  assert.ok(box.x + box.width >= width - 20, "Unused space on the right");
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
  await livePages(page, width);
  assert.equal(reads, 2); // Changing pages costs no request.
  for (const clock of ["relative", "unstable"]) {
    snapshot = { ...full(), clock };
    if (clock === "relative") {
      // A full steady window keeps its finding.
      await page.clock.fastForward(15100);
      await text("signal", "Possible lock contention");
      snapshot.points = snapshot.points.map((p) => [...p.slice(0, 6), null]);
    }
    await page.clock.fastForward(15100);
    await text(
      "signal",
      clock === "relative"
        ? "Live rates are available"
        : "Waiting for stable samples",
    );
    assert.match(
      await page.locator("#reason").innerText(),
      clock === "relative"
        ? /needs six steady minutes/
        : /Rates and incident analysis are paused/,
    );
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
  }
  snapshot = {
    ...full(),
    quiet: 4,
    schedule: null,
    queries: [],
    points: [
      [16, 0, 0, 1, 0, null, null],
      [1, 0, 0, 1, 0, null, null],
    ],
  };
  await page.clock.fastForward(15100);
  await page
    .getByText("No completed statements", { exact: true })
    .waitFor({ timeout: 5000 });
  await page
    .getByText("No completed statements in the last minute.")
    .waitFor({ timeout: 5000 });
  snapshot = {
    ...snapshot,
    points: [[76, 0, 0, 1, 0, 0.034, null], ...snapshot.points],
  };
  await page.clock.fastForward(15100);
  await page.getByText("Last 0.034 ms · 76s ago").waitFor({ timeout: 5000 });
  await text("mean", "—");
  await page
    .getByText("1 interval", { exact: true })
    .waitFor({ timeout: 5000 });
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
    await Promise.all([360, 1280, 2540].map((width) => screen(browser, width)));
    console.log("Verified the public site at 360, 1280 and 2540 px");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
