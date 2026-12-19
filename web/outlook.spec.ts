import { test, expect } from "@playwright/test";
import type { S } from "./data";
import { outlook } from "./outlook";
const rows = () =>
  Array.from(
    { length: 21 },
    (_, i) =>
      ({
        slot_utc: new Date(i * 15000).toISOString(),
        quality: {},
        commits_per_s: 10 + i,
      }) as S["Metric"],
  );
const predict = (data: S["Metric"][]) => outlook(data, 300000, "commits_per_s");
test("holds out spikes and forecasts the next regular slot", () => {
  const data = rows();
  expect(predict(data)).toMatchObject({ anomaly: false, next: 31 });
  data[20].commits_per_s = 999;
  data[4].commits_per_s = 444;
  expect(predict(data)).toMatchObject({
    anomaly: true,
    expected: 30,
    next: 31,
  });
});
test("abstains on missing, skewed, reset and stale observations", () => {
  const data = rows();
  expect(predict(data.slice(1))).toBeNull();
  for (const patch of [
    { quality: { clock_skew: true } },
    { commits_per_s: null },
    { rate_reason: "restart" },
    { slot_utc: data[4].slot_utc },
  ]) {
    const invalid = rows();
    Object.assign(invalid[5], patch);
    expect(predict(invalid)).toBeNull();
  }
});
test("flat, noisy and descending series have bounded nonnegative projections", () => {
  for (const fn of [
    (i: number) => 0,
    (i: number) => 10 + (i % 2) * 0.2,
    (i: number) => 20 - i,
  ]) {
    const data = rows();
    data.forEach((r, i) => (r.commits_per_s = fn(i)));
    expect(predict(data)?.anomaly).toBe(false);
    expect(predict(data)?.next).toBeGreaterThanOrEqual(0);
  }
});
