const { chromium, request } = require("@playwright/test");
const assert = require("node:assert/strict");
const { randomBytes, randomUUID } = require("node:crypto");
const origin = "https://localhost:8444";
const password = () => randomBytes(24).toString("hex");

async function check() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    async function signup(handle, secret) {
      const page = await browser.newPage({
        ignoreHTTPSErrors: true,
        viewport: { width: 375, height: 812 },
      });
      page.setDefaultTimeout(6000);
      await page.goto(origin);
      await page.getByRole("link", { name: "Create workspace" }).click();
      await page.getByLabel("Organization").fill("Same name <em>test</em>");
      await page.getByLabel("Username").fill(handle);
      await page.getByLabel("Password").fill(secret);
      await page.getByRole("button").click();
      await page.getByText("No databases connected").waitFor();
      assert.equal(await page.locator("em").count(), 0);
      assert.equal(
        await page.evaluate(() => document.documentElement.scrollWidth),
        375,
      );
      return page;
    }
    const secret = password();
    const a = await signup("Alice", secret);
    const b = await signup("Bob", password());
    const me = async (page, query = "") =>
      (await page.request.get(origin + "/api/v1/me" + query)).json();
    const alice = await me(a),
      bob = await me(b);
    assert.equal(alice.handle, "alice");
    assert.equal(bob.handle, "bob");
    assert.equal(alice.organization, bob.organization);
    assert.ok(alice.organization_id && bob.organization_id);
    assert.notEqual(alice.organization_id, bob.organization_id);
    assert.deepEqual(
      await me(a, "?organization_id=" + bob.organization_id),
      alice,
    );
    assert.equal(
      (await a.request.get(origin + "/api/v1/metrics")).status(),
      404,
    );
    const post = async (path, form, from = origin) =>
      (
        await a.request.post(origin + path, {
          headers: { Origin: from },
          form,
          maxRedirects: 0,
        })
      ).status();
    assert.equal(await post("/logout", {}, "https://example.invalid"), 403);
    const [cookie] = await a.context().cookies();
    assert.ok(cookie.secure && cookie.httpOnly && cookie.sameSite === "Strict");
    await a.getByRole("button", { name: "Sign out" }).click();
    await a.getByLabel("Password").waitFor();
    const unauthorized = async () =>
      assert.equal((await a.request.get(origin + "/api/v1/me")).status(), 401);
    await unauthorized();
    await a.context().addCookies([cookie]);
    await unauthorized();
    const form = { handle: "alice", password: secret };
    assert.equal(await post("/login", { ...form, password: password() }), 401);
    assert.equal(
      await post("/signup", { ...form, organization: "other" }),
      401,
    );
    assert.equal(
      await post("/signup", {
        ...form,
        organization: "other",
        organization_id: bob.organization_id,
      }),
      400,
    );
    await a.getByLabel("Username").fill("ALICE");
    await a.getByLabel("Password").fill(secret);
    await a.getByRole("button").click();
    await a.getByText("No databases connected").waitFor();
    assert.deepEqual(await me(a), alice);
    assert.deepEqual(await me(b), bob);
    const register = async () => {
      await a.getByLabel("Database alias").fill("inventory-lab");
      await a.getByRole("button", { name: "Register database" }).click();
    };
    const readToken = async () => {
      const token = await a.getByLabel("Installation token").inputValue();
      assert.ok(/^[A-Za-z0-9_-]{43}$/.test(token));
      assert.ok(!a.url().includes(token));
      await a.getByText("Return to workspace").click();
      await a.getByText("Waiting for agent").waitFor();
      assert.ok(!(await a.content()).includes(token));
      assert.equal(
        await a.evaluate(() => document.documentElement.scrollWidth),
        375,
      );
      return token;
    };
    await register();
    const first = await readToken();
    const agent = await request.newContext({ ignoreHTTPSErrors: true });
    try {
      const response = await agent.post(origin + "/api/v2/agent/heartbeat", {
        headers: { Authorization: "Bearer " + first },
        data: {
          version: 2,
          engine: "postgresql",
          epoch: randomUUID(),
          event_id: randomUUID(),
          sequence: 1,
          observed: Math.floor(Date.now() / 1000),
          poll: 0,
          status: "starting",
          queued: 0,
          oldest_seconds: 0,
          dropped: 0,
          storage_error: false,
        },
      });
      assert.equal(response.status(), 201);
      const epoch = randomUUID(),
        group = randomUUID();
      const end = Math.floor(Date.now() / 15000) * 15;
      for (let i = 0; i <= 24; i++) {
        const observed = end - (24 - i) * 15;
        const locks = i > 20 ? 1 : 0;
        const result = await agent.post(origin + "/api/v2/agent/samples", {
          headers: { Authorization: "Bearer " + first },
          data: {
            version: 2,
            engine: "postgresql",
            event_id: randomUUID(),
            epoch,
            sequence: i,
            observed,
            tick: i * 15,
            status: "available",
            commits: i,
            rollbacks: 0,
            restart: 1,
            scope: "database",
            target_time: observed,
            activity: "available",
            active: 2,
            waits: locks,
            queries: {
              status: "available",
              reset_us: 1,
              evictions: 0,
              truncated: false,
              groups: [
                {
                  group,
                  calls: i * 10,
                  execution_us: i * 100000 + Math.max(i - 20, 0) * 300000,
                  locks,
                },
              ],
            },
          },
        });
        assert.equal(result.status(), 201);
      }
      await a.reload();
      await a.getByRole("link", { name: "Query performance" }).click();
      await a
        .getByRole("heading", { name: "Possible lock contention" })
        .waitFor();
      await a.getByText("Why slower?").click();
      await a
        .getByRole("heading", { name: "Execution time increased" })
        .waitFor();
      assert.equal(
        await a.evaluate(() => document.documentElement.scrollWidth),
        375,
      );
      const url =
        origin +
        (await a
          .getByText("Inspect evidence JSON", { exact: false })
          .getAttribute("href"));
      assert.equal((await b.request.get(url)).status(), 404);
      assert.equal((await agent.get(url)).status(), 401);
      const report = await (await a.request.get(url)).json();
      assert.equal(report.copilot.samples.length, 25);
      assert.equal(report.ranking[0].group, group);
      assert.equal(report.ranking[0].current.mean_ms, 40);
      await a.goto(origin);
    } finally {
      await agent.dispose();
    }
    await a.reload();
    await a.getByText("Alert policy · Enabled").click();
    await a.getByLabel("Consecutive failed polls").fill("4");
    await a.getByRole("button", { name: "Mute for one hour" }).click();
    await a.getByText(/Alert policy · Muted/).click();
    assert.equal(
      await a.getByLabel("Consecutive failed polls").inputValue(),
      "4",
    );
    await a.getByRole("button", { name: "Save and enable" }).click();
    await a.getByText("Alert policy · Enabled").waitFor();
    assert.equal(
      await a.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    await b.reload();
    assert.equal(await b.locator("article.installation").count(), 0);
    const manage = async (name) => {
      await a.getByText("Manage token").click();
      await a.getByRole("checkbox").check();
      await a.getByRole("button", { name }).click();
    };
    await manage("Rotate token");
    assert.ok((await readToken()) !== first);
    await manage("Revoke access");
    await a.getByText("No databases connected").waitFor();
    for (let i = 0; i < 20; i++) await post("/login", {});
    assert.equal(await post("/login", form), 429);
    console.log(
      "Isolated organizations, login, CSRF, revocation and rate limit passed",
    );
  } finally {
    await browser.close();
  }
}
check().catch((e) => {
  console.error(
    e.name,
    e.stack.split("\n").filter((l) => l.includes("tenants-check.cjs")),
  );
  process.exitCode = 1;
});
