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
