import { test, expect, Page } from "@playwright/test";
test.use({
  baseURL: "http://127.0.0.1:8765",
  launchOptions: { executablePath: process.env.CHROMIUM_PATH },
});
const now = "2026-01-01T12:00:00Z";
const id = "5dc0b82f-6125-4f09-a4ce-aeb540aab110";
const summary = {
  calls: 60,
  seconds: 60,
  calls_per_s: 1,
  execution_ms: 1800,
  mean_ms: 30,
  lock_samples: 2,
};
const hit = { group_id: id, id, rule_code: "slowdown" };
async function mock(page: Page, mode = "normal") {
  const windows: string[] = [];
  let first: { start: string | null; end: string } | undefined;
  const requests: string[] = [];
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => requests.push(r.method() + " " + r.url()));
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname.slice(8);
    const end = url.searchParams.get("to") || now;
    const start = url.searchParams.get("from");
    const stale = mode === "stale";
    const status = mode === "restricted" ? "denied" : "available";
    const pageData = { start, end, next_cursor: null };
    if (start) windows.push(start + "/" + end);
    const row = {
      slot_utc: end,
      quality: { activity: status },
      commits_per_s: 0,
      active_count: null,
      lock_wait_count: null,
      rollbacks_per_s: 0,
    };
    if (path === "health")
      return route.fulfill({
        status: stale ? 503 : 200,
        json: {
          ready: !stale,
          repository: "available",
          target: "available",
          failure_count: +stale,
          last_failure: stale ? { at: now, reason: "timeout" } : null,
          capabilities: {
            scope: "database",
            transactions: "available",
            statements: status,
            activity: status,
            wait_attribution: status,
          },
          freshness: { transactions: { stale, last_success: now } },
        },
      });
    if (mode === "failed")
      return route.fulfill({
        status: 503,
        json: { message: "PRIVATE_CANARY" },
      });
    if (mode === "paged" && path === "metrics") {
      if (!first) {
        first = { start, end };
        return route.fulfill({
          json: {
            ...first,
            items: [
              {
                ...row,
                slot_utc: new Date(Date.parse(end) - 15000).toISOString(),
              },
            ],
            next_cursor: "abc+/=",
            expected_slots: 2,
            available_slots: 2,
          },
        });
      }
      expect(url.searchParams.get("cursor")).toEqual("abc+/=");
      expect(url.searchParams.has("from") || url.searchParams.has("to")).toBe(
        false,
      );
      return route.fulfill({
        json: {
          ...first,
          items: [{ ...row, slot_utc: first.end, commits_per_s: 31 }],
          next_cursor: null,
        },
      });
    }
    if (path === "metrics")
      return route.fulfill({
        json: {
          ...pageData,
          items: [row],
          expected_slots: 2,
          available_slots: 1,
        },
      });
    if (path === "queries")
      return route.fulfill({
        json: {
          ...pageData,
          items:
            status === "denied"
              ? []
              : [
                  {
                    ...summary,
                    group_id: id,
                    baseline_reason: "gap",
                    sql: "PRIVATE_CANARY",
                  },
                ],
          excluded_groups: 0,
          reason: status,
        },
      });
    if (path === "queries/" + id)
      return route.fulfill({
        json: {
          ...pageData,
          items: [{ slot_utc: end, interval: null, reason: "restart" }],
        },
      });
    if (path === "findings")
      return route.fulfill({
        json: {
          ...pageData,
          items: [
            {
              id,
              end_at: now,
              result:
                status === "denied"
                  ? { status: "insufficient", reason: "denied" }
                  : { status: "matched" },
              findings: status === "denied" ? [] : [hit],
            },
          ],
        },
      });
    if (path === "findings/" + id)
      return route.fulfill({
        json: {
          ...hit,
          start_at: "2026-01-01T11:54:00Z",
          current_start: "2026-01-01T11:59:00Z",
          end_at: now,
          rule_version: "1",
          details: {
            baseline: { ...summary, mean_ms: 10, execution_ms: 600 },
            current: summary,
            mean_ratio: 3,
            rate_ratio: 1,
            thresholds: { min_calls: 20 },
            next_check: "Check distribution",
            alternative: "I/O",
            caveat: "Sampled",
          },
          evidence: [
            {
              sample_id: id,
              slot_utc: now,
              window: "current",
              calls: 60,
              total_exec_ms: 1800,
            },
          ],
        },
      });
    return route.abort();
  });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Database overview" }),
  ).toBeVisible();
  return { windows, requests, errors };
}
test("same window, keyboard drill-down and pinned evidence", async ({
  page,
}) => {
  const { windows, requests, errors } = await mock(page);
  await expect(page.getByText("Tracked queries")).toBeVisible();
  await page.getByRole("button", { name: "5m", exact: true }).click();
  const group = page.getByRole("button", { name: /^5dc0/ });
  await expect(group).toBeVisible();
  expect(windows.length).toBe(6);
  expect(new Set(windows.slice(3)).size).toBe(1);
  expect(windows[0]).not.toEqual(windows[3]);
  await group.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("restart")).toBeVisible();
  expect(windows[6]).toEqual(windows[3]);
  await page.keyboard.press("Escape");
  await expect(group).toBeFocused();
  await page.getByRole("button", { name: /slowdown/ }).click();
  await expect(page.getByText(/Baseline from 2026-01-01 11:54/)).toBeVisible();
  await expect(page.getByText(/Check distribution/)).toBeVisible();
  await page.getByText(/Input samples/).click();
  await expect(page.getByRole("cell", { name: id })).toBeVisible();
  expect(
    requests.every((r) => r.startsWith("GET http://127.0.0.1:8765/")),
  ).toBeTruthy();
  expect(requests.join("")).not.toContain("PRIVATE_CANARY");
  await expect(page.locator("body")).not.toContainText("PRIVATE_CANARY");
  expect(errors).toEqual([]);
});
test("503 preserves history while exposing stale success and latest failure", async ({
  page,
}) => {
  await mock(page, "stale");
  await expect(page.getByText("available · stale")).toBeVisible();
  await expect(page.getByText(/Latest failure timeout/)).toBeVisible();
  await expect(page.getByRole("img")).toBeVisible();
  await page.getByText(/Inspect samples/).click();
  await expect(page.getByText("gap", { exact: true }).first()).toBeVisible();
});
test("restricted mobile view never renders a missing count as zero", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 760 });
  await mock(page, "restricted");
  await expect(page.getByText(/insufficient · denied/)).toBeVisible();
  await page.getByRole("button", { name: /Lock waits —/ }).click();
  await expect(page.getByText(/No usable samples/)).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
});
test("storage failure hides raw response", async ({ page }) => {
  await mock(page, "failed");
  await expect(page.getByText(/Data unavailable/)).toBeVisible();
  await expect(page.locator("body")).not.toContainText("PRIVATE_CANARY");
});
test("cursor alone continues the snapshot and retains both pages", async ({
  page,
}) => {
  await mock(page, "paged");
  await expect(page.getByText(/2 usable points/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Commits\/s 31/ }),
  ).toBeVisible();
});
