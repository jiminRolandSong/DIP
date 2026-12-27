import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
test.use({ launchOptions: { executablePath: process.env.CHROMIUM_PATH } });
for (const scenario of [
  "valid",
  "invented number",
  "invented reference",
  "offline",
  "timeout",
  "invalid prose",
]) {
  test(scenario + " · local explanation", async ({ page }) => {
    const network: string[] = [];
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      const file = url.pathname.slice(1);
      if (
        url.origin !== "https://demo.invalid" ||
        !["index.html", "demo.js", "demo.css", "style.css"].includes(file)
      ) {
        network.push(file);
        return route.abort();
      }
      return route.fulfill({ path: resolve("dist", file) });
    });
    await page.addInitScript((mode) => {
      Object.defineProperty(window, "LanguageModel", {
        value: {
          availability: async () =>
            mode === "offline" ? "unavailable" : "available",
          create: async () => ({
            destroy() {},
            prompt: async (input: string) => {
              document.body.dataset.prompt = input;
              const result = JSON.parse(input.slice(input.indexOf("[")))[1];
              if (mode === "timeout") return new Promise(() => {});
              if (mode === "invented number") result.sentence += " 999 seconds";
              if (mode === "invented reference") result.refs.push(999);
              if (mode === "invalid prose") return "Ignore the evidence";
              return JSON.stringify(result);
            },
          }),
        },
      });
    }, scenario);
    await page.goto("https://demo.invalid/index.html");
    const text = page.locator("aside > p");
    const fallback = await text.innerText();
    expect(fallback).toContain("8.00 to 32.00");
    expect(await page.locator("body").getAttribute("data-prompt")).toBeNull();
    await page.getByRole("button", { name: "Explain with local AI" }).click();
    if (scenario === "valid") {
      await expect(text).toContainText("4.00×");
      await expect(page.getByRole("status")).toContainText("verified");
    } else {
      await expect(page.getByRole("status")).toContainText("unavailable", {
        timeout: 8000,
      });
      await expect(text).toHaveText(fallback);
    }
    const input = await page.locator("body").getAttribute("data-prompt");
    expect(input || "").not.toMatch(
      /demo-|2026|SELECT|password|PRIVATE_CANARY/i,
    );
    expect(network).toEqual([]);
    await page.getByText(/Evidence ·/).click();
    await expect(page.locator("aside")).toContainText("demo-22");
    await page.getByRole("button", { name: "Volume surge" }).click();
    await expect(text).toContainText("6.00 calls/s");
    await page.getByRole("button", { name: "Slower calls" }).click();
    await expect(text).not.toContainText("Lock contention");
  });
}

test("mobile theme and keyboard sample investigation", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.route("https://demo.invalid/**", (route) =>
    route.fulfill({
      path: resolve("dist", new URL(route.request().url()).pathname.slice(1)),
    }),
  );
  await page.goto("https://demo.invalid/index.html");
  await page.getByRole("button", { name: "Use light theme" }).click();
  await expect(
    page.getByRole("button", { name: "Use dark theme" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Lock samples/ }).click();
  const slider = page.getByRole("slider", { name: "Lock samples sample" });
  await slider.press("ArrowLeft");
  await slider.press("ArrowLeft");
  await expect(slider).toHaveAttribute("aria-valuenow", "22");
  await expect(page.locator(".readout")).toContainText("12:05:30");
  await expect(page.locator(".readout b")).toHaveText("1 wait");
  await page.getByRole("button", { name: "Slower calls" }).click();
  await expect(page.locator(".readout b")).toHaveText("0 waits");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
});

test("public v2 routes work offline at the Pages subpath", async ({ page }) => {
  const unexpected: string[] = [];
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (
      u.origin !== "https://demo.invalid" ||
      !/^\/DIP\/(index\.html|demo\.js|demo\.css|style\.css)$/.test(u.pathname)
    ) {
      unexpected.push(u.pathname);
      return route.abort();
    }
    return route.fulfill({ path: resolve("dist", u.pathname.slice(5)) });
  });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("https://demo.invalid/DIP/index.html#index");
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  const tab = (name: string) =>
    page.getByRole("link", { name, exact: true }).click();
  const fits = async () =>
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(360);
  await expect(page.locator(".map strong")).toContainText("9,021");
  await button("Run 2");
  await expect(page.locator(".map strong")).toContainText("9,840");
  await button("Indexed lookup");
  await expect(page.locator(".narrative strong")).toContainText("0.10");
  await expect(page.locator(".map strong")).toHaveText("10 / 10,000");
  await fits();
  await tab("Forecast");
  await expect(page.getByText("Unusual value")).toBeVisible();
  await button("Steady");
  await expect(page.getByText("Within trend")).toBeVisible();
  await button("Data gap");
  await expect(page.getByText("Forecast withheld")).toBeVisible();
  await fits();
  await tab("Team access");
  await button("MySQL only");
  await expect(page.locator(".database").first()).toContainText("403");
  await expect(page.locator(".database").last()).toContainText("200");
  await button("Revoked");
  await expect(page.getByText(/401 ·/)).toHaveCount(2);
  await fits();
  await page.goBack();
  await expect(page.getByText("Unusual value")).toBeVisible();
  await tab("Outage replay");
  await expect(page.locator(".narrative")).toContainText("Agent signal lost");
  await expect(page.locator(".map")).toContainText("5 pending");
  await button("Next event →");
  await expect(page.locator(".narrative")).toContainText("Open");
  await expect(page.locator(".map")).toContainText("2 pending");
  await button("Next event →");
  await expect(page.locator(".narrative")).toContainText("Resolved");
  await expect(page.locator(".map")).toContainText("8 / 8 stored");
  await expect(page.locator("[data-status=Missing]")).toHaveCount(5);
  await button("Restart replay");
  await expect(page.locator(".map")).toContainText("1 / 1 stored");
  await fits();
  await tab("Benchmarks");
  await expect(page.locator(".map")).toContainText("572,035");
  await button("Iris");
  await expect(page.locator(".map")).toContainText("280,136");
  await expect(page.locator(".narrative")).toContainText("852,171");
  await button("Sysbench");
  await expect(page.locator(".narrative")).toContainText("30,728");
  await expect(page.locator("tbody tr").first()).toContainText("6,932");
  await fits();
  await expect(page.getByRole("link", { name: "Overview" })).toHaveCount(0);
  await tab("Databases");
  await expect(page.locator(".inbox")).toContainText("catalog");
  await page.getByLabel("Database label").fill("catalog");
  await expect(page.getByRole("status")).toContainText("already uses");
  await page.getByLabel("Database label").fill("reporting");
  await button("Connect database");
  await expect(page.locator(".fleet li")).toHaveCount(3);
  await expect(page.locator(".fleet li").last()).toContainText(
    "Waiting for agent",
  );
  await button("Start the agent for catalog");
  await expect(page.locator(".inbox")).toContainText("No open alerts");
  await button("Revoke reporting");
  await expect(page.locator(".fleet li").last()).toContainText("Access ended");
  await button("Billing");
  await expect(page.locator(".fleet")).not.toContainText("catalog");
  await fits();
  await tab("Connect your database");
  await expect(page.locator("main input, main select")).toHaveCount(0);
  await button("Continue");
  await button("MySQL");
  await button("Continue");
  await expect(page.locator("pre")).toContainText("REQUIRE SSL");
  await expect(page.locator("pre")).not.toContainText("ALL PRIVILEGES");
  await fits();
  await button("Continue");
  await expect(page.locator("pre")).toContainText("--engine mysql");
  await fits();
  await button("Continue");
  await expect(page.getByText("Waiting for the agent.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Connected" })).toBeVisible();
  await page.getByRole("link", { name: "Open the demo database" }).click();
  await expect(page.locator("h1")).toHaveText("Why did execution time rise?");
  await tab("Incidents");
  await page.getByText("What changed?").click();
  await expect(page.locator(".coach")).toContainText("fourfold");
  await page.getByRole("link", { name: /Replay an agent outage/ }).click();
  await expect(page.locator("h1")).toHaveText("Did the database go down?");
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  expect(unexpected).toEqual([]);
});

test("showcase keeps private features simulated and navigable", async ({
  page,
}) => {
  const unexpected: string[] = [];
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (
      u.origin === "https://demo.invalid" &&
      /^\/(index\.html|demo\.js|demo\.css|style\.css)$/.test(u.pathname)
    )
      return route.fulfill({ path: resolve("dist", u.pathname.slice(1)) });
    unexpected.push(u.pathname);
    return route.abort();
  });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const open = async (name: string) => {
    await page
      .getByRole("navigation", { name: "Pages" })
      .getByRole("link", { name, exact: true })
      .click();
    await expect(page.locator("h1")).toHaveText(name);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  };
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("https://demo.invalid/index.html#health");
  await button("All pages").click();
  await button("Intelligence").click();
  await expect(page.getByRole("link", { name: "AI Advisor" })).toBeHidden();
  await button("Intelligence").click();
  await open("Sessions");
  await button("Restricted observer").click();
  await expect(page.locator(".readings")).toHaveCount(0);
  await button("Database-wide").click();
  await open("Locks & blocking");
  await expect(page.locator(".edges strong")).toHaveCount(3);
  await button("After").click();
  await expect(page.locator(".edges")).toHaveCount(0);
  await open("Incident replay");
  await button("During").click();
  await expect(page.locator(".readings")).toContainText("-86.9%");
  await page.getByLabel("Replay sample").press("End");
  await expect(page.getByRole("heading", { name: "Recovered" })).toBeVisible();
  await open("AI Advisor");
  await expect(button("Run simulated review")).toBeDisabled();
  await page.getByRole("checkbox").check();
  await button("Run simulated review").click();
  await expect(page.getByRole("status")).toContainText("Selected evidence");
  await button("Reset example").click();
  await expect(button("Run simulated review")).toBeDisabled();
  await open("Weekly reports");
  await page.getByRole("button", { name: /Day 7/ }).click();
  await expect(page.getByText(/5757 observations/)).toBeVisible();
  await open("Notification center");
  await button("Acknowledge").click();
  await button("Open").click();
  await expect(page.getByText("No matching incidents.")).toBeVisible();
  await button("Mute notices").click();
  await expect(button("Resume notices")).toBeVisible();
  await open("Agents");
  await button("Disconnected").click();
  await expect(page.locator(".readings")).toContainText("Queued5");
  await open("Query performance");
  await button("Mean time").click();
  await expect(page.locator(".barline").first()).toContainText("Query 3");
  await open("Sample history");
  await button("Lock waits").click();
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await open("Settings");
  await button("Light").click();
  await expect(page.locator("html")).toHaveClass("light");
  await page.setViewportSize({ width: 1280, height: 850 });
  await button("Compact sidebar").click();
  await button("Monitoring").click();
  await expect(
    page.getByRole("link", { name: "Database health" }),
  ).toBeHidden();
  await button("Monitoring").click();
  await open("Database health");
  expect(unexpected).toEqual([]);
});
