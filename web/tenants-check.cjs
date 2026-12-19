const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto");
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
