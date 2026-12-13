import { useState, type PointerEvent } from "react";
import { Icon } from "./chrome";

type Metric = {
  name: string;
  unit: string;
  icon: "clock" | "pulse" | "lock" | "bars";
  values: number[];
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
function Spark({ values }: { values: number[] }) {
  const max = Math.max(1, ...values);
  const path = values
    .map((v, i) => (i ? "L" : "M") + i * 4 + " " + (37 - (v / max) * 32))
    .join(" ");
  return (
    <svg aria-hidden="true" viewBox="0 0 94 42" className="spark">
      <path d={path + " V42H0Z"} fill="currentColor" opacity=".1" />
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
export function Trends({ metrics }: { metrics: Metric[] }) {
  const [selected, set] = useState(0);
  const [hover, focus] = useState<number | null>(null);
  const m = metrics[selected];
  const max = [80, 40, 8, 1][selected];
  const y = (v: number) => 200 - (v / max) * 184;
  const val = m.values;
  const path = (a: number, b: number) =>
    val
      .slice(a, b)
      .map((v, i) => (i ? "L" : "M") + (a + i + 1) * 40 + " " + y(v))
      .join(" ");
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
  const timestamp =
    "12:0" + Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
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
                {t.value === t.base
                  ? "Steady"
                  : t.base
                    ? t.value / t.base + "×"
                    : "+" + t.value}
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
          {timestamp} UTC
          <b>
            {Number(val[i].toFixed(2))}{" "}
            {m.unit || (val[i] === 1 ? "wait" : "waits")}
          </b>
        </div>
        <div className="chart">
          <div className="scale">
            {[4, 3, 2, 1, 0].map((j) => (
              <span key={j}>{(max * j) / 4}</span>
            ))}
          </div>
          <svg
            role="slider"
            aria-label={m.name + " sample"}
            aria-valuemin={1}
            aria-valuemax={24}
            aria-valuenow={i + 1}
            aria-valuetext={timestamp + " " + val[i].toFixed(2) + " " + m.unit}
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
                <path
                  d={path(a, b) + `V200H${(a + 1) * 40}Z`}
                  fill={`url(#fill${n})`}
                />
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
            {val.map((v, j) => (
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
            ))}
          </svg>
        </div>
        <div className="axis">
          {[0, 1, 2, 3, 4, 5, 6].map((n) => (
            <span key={n}>12:0{n}</span>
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
