import type { S } from "./data";

type Series =
  "commits_per_s" | "rollbacks_per_s" | "active_count" | "lock_wait_count";
function median(values: number[]) {
  values.sort((a, b) => a - b);
  const mid = Math.floor(values.length / 2);
  return (values[mid] + values[values.length - 1 - mid]) / 2;
}

// Theil–Sen on 20 preceding slots. Hold out the current slot even for the projection.
export function outlook(rows: S["Metric"][], end: number, key: Series) {
  const window = rows.slice(-21);
  if (
    window.length !== 21 ||
    window.some(
      (r, i) =>
        Date.parse(r.slot_utc) !== end - (20 - i) * 15000 ||
        r.rate_reason ||
        r.quality.clock_skew ||
        !Number.isFinite(r[key]) ||
        r[key]! < 0,
    )
  )
    return null;
  const points = window.map((r) => r[key]!);
  const current = points.pop()!;
  const slope = median(
    points.flatMap((a, i) =>
      points.slice(i + 1).map((b, j) => (b - a) / (j + 1)),
    ),
  );
  const intercept = median(points.map((v, i) => v - i * slope));
  const residual = median(
    points.map((v, i) => Math.abs(v - (intercept + i * slope))),
  );
  const expected = Math.max(0, intercept + 20 * slope);
  const next = Math.max(0, intercept + 21 * slope);
  const tolerance = Math.max(
    key.endsWith("_per_s") ? 1 / 15 : 1,
    expected * 0.1,
    3.5 * 1.4826 * residual,
  );
  if (![expected, next, tolerance].every(Number.isFinite)) return null;
  return {
    expected,
    next,
    tolerance,
    anomaly: Math.abs(current - expected) > tolerance,
  };
}
