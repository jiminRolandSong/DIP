import { useState, type PointerEvent } from "react";
import { Icon } from "./chrome";

type Metric = {
  name: string;
  unit: string;
  icon: "clock" | "pulse" | "lock" | "bars";
  values: (number | null)[];
  base: number;
  value: number;
};
const execution = [
  12, 16, 18, 14, 19, 13, 10, 17, 22, 19, 15, 14, 20, 12, 15, 21, 17, 14, 13,
  19,
];
const rates = [
  2, 1.8, 2.2, 2, 2, 1.8, 2.2, 2, 2, 1.8, 2.2, 2, 2, 1.8, 2.2, 2, 2, 1.8, 2.2,
  2,
];
export function signals(rate: number, mean: number, lock: boolean): Metric[] {
  const calls = [...rates, ...(rate === 2 ? [2, 2, 2, 2] : [5, 6, 7, 6])];
  const work = [
    ...execution,
    ...(rate === 2 ? [44, 76, 72, 64] : [40, 48, 56, 48]),
  ];
  return [
    {
      name: "Execution time",
      unit: "ms/s",
      icon: "pulse",
      values: work,
      base: 16,
      value: rate * mean,
    },
    {
      name: "Mean latency",
      unit: "ms",
      icon: "clock",
      values: work.map((v, i) => v / calls[i]),
      base: 8,
      value: mean,
    },
    {
      name: "Call rate",
      unit: "calls/s",
      icon: "bars",
      values: calls,
      base: 2,
      value: rate,
    },
    {
      name: "Lock samples",
      unit: "",
      icon: "lock",
      values: [...Array(20).fill(0), +lock, +lock, 0, 0],
      base: 0,
      value: lock ? 2 : 0,
    },
  ];
}
/** A null value leaves a gap in the line. */
function line(
  values: (number | null)[],
  x: (i: number) => number,
  y: (v: number) => number,
) {
  return values
    .map((v, i) =>
      v === null
        ? ""
        : (i && values[i - 1] !== null ? "L" : "M") + x(i) + " " + y(v),
    )
    .join(" ");
}
const top = (values: (number | null)[]) =>
  Math.max(...values.map((v) => v ?? 0));
/** The next round number above the largest value. */
function ceiling(values: (number | null)[]) {
  const power = 10 ** Math.floor(Math.log10(top(values) || 1));
  return power * [1, 2, 4, 6, 8, 10].find((n) => n * power >= top(values))!;
}
function Spark({ values }: { values: (number | null)[] }) {
  const max = top(values) || 1;
  const path = line(
    values,
    (i) => i * 4,
    (v) => 37 - (v / max) * 32,
  );
  return (
    <svg aria-hidden="true" viewBox="0 0 94 42" className="spark">
      {!values.includes(null) && (
        <path d={path + " V42H0Z"} fill="currentColor" opacity=".1" />
      )}
      <path
        d={path}
        stroke="currentColor"
        strokeWidth="1.8"
        fill="none"
        strokeLinejoin="round"
      />
    </svg>
  );
}
const EXAMPLE = Date.UTC(2026, 0, 1, 12);
const utc = (at: number) => new Date(at).toISOString().slice(11, 19);
/** Without a start time this is the fixed example with its fixed scales. */
export function Trends({
  metrics,
  start,
  time = utc,
  zone = " UTC",
}: {
  metrics: Metric[];
  start?: number;
  time?: (at: number) => string;
  zone?: string;
}) {
  const [selected, set] = useState(0);
  const [hover, focus] = useState<number | null>(null);
  const m = metrics[selected];
  const max =
    start === undefined ? [80, 40, 8, 1][selected] : ceiling(m.values);
  const y = (v: number) => 200 - (v / max) * 184;
  const val = m.values;
  const path = (a: number, b: number) =>
    line(val.slice(a, b), (i) => (a + i + 1) * 40, y);
  const i = hover ?? 23,
    sec = (i + 1) * 15;
  function inspect(e: PointerEvent<SVGSVGElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    focus(
      Math.max(
        0,
        Math.min(23, Math.round(((e.clientX - r.left) / r.width) * 24) - 1),
      ),
    );
  }
  const first = start ?? EXAMPLE;
  const timestamp = time(first + sec * 1000);
  const reading = val[i];
  return (
    <>
      <div className="tiles">
        {metrics.map((t, n) => (
          <button
            key={t.name}
            aria-pressed={selected === n}
            onClick={() => set(n)}
          >
            <div>
              <Icon name={t.icon} />
              {t.name}
            </div>
            <strong>
              {t.value}
              <span>{t.unit}</span>
            </strong>
            <div>
              <em>
                {!t.base
                  ? t.value
                    ? "+" + t.value
                    : "Steady"
                  : Math.abs(t.value / t.base - 1) < 0.1
                    ? "Steady"
                    : Number((t.value / t.base).toFixed(1)) + "×"}
              </em>
              <span>vs baseline</span>
            </div>
            <Spark values={t.values} />
          </button>
        ))}
      </div>
      <section className="graph">
        <div className="line">
          <h2>{m.name} trend</h2>
          <span className="legend">
            <i />
            Baseline <i />
            Current
          </span>
        </div>
        <div className="readout" aria-live="polite">
          {timestamp}
          {zone}
          <b>
            {reading === null ? (
              "No calls"
            ) : (
              <>
                {Number(reading.toFixed(2))}{" "}
                {m.unit || (reading === 1 ? "wait" : "waits")}
              </>
            )}
          </b>
        </div>
        <div className="chart">
          <div className="scale">
            {[4, 3, 2, 1, 0].map((j) => (
              <span key={j}>{Number(((max * j) / 4).toPrecision(3))}</span>
            ))}
          </div>
          <svg
            role="slider"
            aria-label={m.name + " sample"}
            aria-valuemin={1}
            aria-valuemax={24}
            aria-valuenow={i + 1}
            aria-valuetext={
              timestamp +
              " " +
              (reading?.toFixed(2) ?? "no calls") +
              " " +
              m.unit
            }
            tabIndex={0}
            onKeyDown={(e) => {
              if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
                e.preventDefault();
                focus(
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? 23
                      : Math.min(
                          23,
                          Math.max(0, i + (e.key === "ArrowLeft" ? -1 : 1)),
                        ),
                );
              }
            }}
            onPointerMove={inspect}
            onPointerDown={inspect}
            onPointerLeave={(e) => {
              if (e.pointerType === "mouse") focus(null);
            }}
            onBlur={() => focus(null)}
            viewBox="0 0 960 216"
            preserveAspectRatio="none"
          >
            <defs>
              {["#39dbb6", "#ff9865"].map((color, n) => (
                <linearGradient key={n} id={"fill" + n} x2="0" y2="1">
                  <stop stopColor={color} stopOpacity=".34" />
                  <stop offset="1" stopColor={color} stopOpacity=".01" />
                </linearGradient>
              ))}
            </defs>
            <rect
              x="800"
              width="160"
              height="200"
              fill="#ff9865"
              opacity=".07"
            />
            {[0, 1, 2, 3, 4].map((v) => (
              <path
                key={v}
                d={`M0 ${y((max * v) / 4)}h960`}
                stroke="var(--grid)"
                strokeDasharray="4 5"
              />
            ))}
            <path d="M800 0V200" stroke="var(--orange)" strokeDasharray="4 4" />
            {[
              [0, 20],
              [19, 24],
            ].map(([a, b], n) => (
              <g className="draw" key={selected + "-" + n}>
                {!val.slice(a, b).includes(null) && (
                  <path
                    d={path(a, b) + `V200H${(a + 1) * 40}Z`}
                    fill={`url(#fill${n})`}
                  />
                )}
                <path
                  d={path(a, b)}
                  stroke={n ? "var(--orange)" : "var(--mint)"}
                  vectorEffect="non-scaling-stroke"
                  strokeWidth="2.6"
                  fill="none"
                  strokeLinejoin="round"
                />
              </g>
            ))}
            <path
              d={`M${(i + 1) * 40} 0V200`}
              stroke="var(--text)"
              opacity=".4"
            />
            {val.map(
              (v, j) =>
                v !== null && (
                  <circle
                    key={j}
                    cx={(j + 1) * 40}
                    cy={y(v)}
                    r={j === i ? 6 : 3}
                    className={j === i ? "selected" : ""}
                    fill={j < 20 ? "var(--mint)" : "var(--orange)"}
                    stroke="var(--card)"
                    strokeWidth="1.5"
                  />
                ),
            )}
          </svg>
        </div>
        <div className="axis">
          {[0, 1, 2, 3, 4, 5, 6].map((n) => (
            <span key={n}>{time(first + n * 60000).slice(0, 5)}</span>
          ))}
        </div>
        <div className="chart-note">
          <Icon name="clock" />
          15s intervals　·　5 min baseline　/　1 min current
        </div>
      </section>
    </>
  );
}
