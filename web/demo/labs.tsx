import { useState } from "react";
import { Icon } from "../chrome";
import { outlook } from "../outlook";
import type { S } from "../data";

const runs = [
  [
    { ms: 1.88, rows: 9021, cost: 907.85 },
    { ms: 0.1, rows: 10, cost: 3.5 },
  ],
  [
    { ms: 2.28, rows: 9840, cost: 989.75 },
    { ms: 0.1, rows: 10, cost: 3.5 },
  ],
];
export function IndexLab() {
  const [indexed, toggle] = useState(false);
  const [trial, setTrial] = useState(0);
  const [scan, lookup] = runs[trial];
  const active = indexed ? lookup : scan;
  return (
    <>
      <div className="line intro">
        <div>
          <h1>Can an index cut the work?</h1>
          <p>MySQL 8.4 · Synthetic orders · 10,000 rows</p>
        </div>
        <nav aria-label="Access path">
          {["Full scan", "Indexed lookup"].map((name, i) => (
            <button
              key={name}
              aria-pressed={indexed === !!i}
              onClick={() => toggle(!!i)}
            >
              {name}
            </button>
          ))}
        </nav>
      </div>
      <div className="story">
        <section className="map">
          <div className="line">
            <h2>
              <Icon name="scan" />
              Estimated rows examined
            </h2>
            <small>EXPLAIN · {indexed ? "ref" : "ALL"}</small>
          </div>
          <strong className="big">
            {active.rows.toLocaleString("en-US")} <span>/ 10,000</span>
          </strong>
          <svg
            viewBox="0 0 500 200"
            role="img"
            aria-label={active.rows + " estimated rows examined out of 10000"}
          >
            <defs>
              <pattern
                id="cells"
                width="10"
                height="10"
                patternUnits="userSpaceOnUse"
              >
                <rect width="8" height="8" rx="1.6" fill="white" />
              </pattern>
              <mask id="matrix">
                <rect width="500" height="200" fill="url(#cells)" />
              </mask>
            </defs>
            <g mask="url(#matrix)">
              <rect width="500" height="200" fill="var(--grid)" />
              <path
                key={active.rows}
                className="draw"
                fill={indexed ? "var(--mint)" : "var(--orange)"}
                d={`M0 0H500V${Math.floor(active.rows / 500) * 10}H${active.rows % 500}v10H0Z`}
              />
            </g>
          </svg>
          <p>
            Each block represents 10 rows. Highlighted blocks show estimated
            work.
          </p>
        </section>
        <section className="narrative">
          <h2>
            <Icon name="clock" /> Median round trip
          </h2>
          <strong className="big">
            {active.ms.toFixed(2)} <span>ms</span>
          </strong>
          {[scan, lookup].map((v, i) => (
            <div className="bar" key={i}>
              <div className="line">
                {i ? "Indexed lookup" : "Full scan"}
                <b>{v.ms.toFixed(2)} ms</b>
              </div>
              <svg viewBox="0 0 400 8" aria-hidden="true">
                <rect rx="4" width="400" height="8" fill="var(--grid)" />
                <rect
                  rx="4"
                  width={(400 * v.ms) / scan.ms}
                  height="8"
                  fill={i ? "var(--mint)" : "var(--orange)"}
                />
              </svg>
            </div>
          ))}
          <h3>{indexed ? "Follow the buyer index" : "Read the table"}</h3>
          <p>
            {indexed
              ? "A B-tree lookup narrows the equality filter to ten matches before summing the amounts."
              : "Without the index, MySQL scans the table to find the same ten matching orders."}
          </p>
          <p>Optimizer cost {active.cost} · Same verified sum</p>
          <div className="controls">
            {runs.map((_, i) => (
              <button
                key={i}
                aria-pressed={i === trial}
                onClick={() => setTrial(i)}
              >
                Run {i + 1}
              </button>
            ))}
          </div>
        </section>
      </div>
      <section>
        <h2>How to read this experiment</h2>
        <p>
          Replay of two lab runs. Each timing is the median of 11 warm round
          trips on a temporary table. The optimizer estimates rows and cost.
          Index creation, storage and write overhead were excluded. Switching
          plans here only changes the replay.
        </p>
      </section>
    </>
  );
}

const pattern = [
  10, 11, 10, 9, 11, 10, 12, 11, 13, 12, 11, 13, 12, 14, 13, 12, 14, 13, 15, 14,
];
export function Forecast() {
  const [mode, choose] = useState(1);
  const end = Date.UTC(2026, 0, 1, 12, 5);
  const values = [...pattern, mode === 1 ? 28 : 15];
  const rows = values.map(
    (v, i) =>
      ({
        slot_utc: new Date(end + (i - 20) * 15000).toISOString(),
        quality: {},
        commits_per_s: mode === 2 && i === 15 ? null : v,
      }) as S["Metric"],
  );
  const result = outlook(rows, end, "commits_per_s");
  const y = (v: number) => 260 - 8 * v;
  return (
    <>
      <div className="line intro">
        <div>
          <h1>Is this spike unusual?</h1>
          <p>PostgreSQL · Commits per second · 15s intervals</p>
        </div>
        <nav aria-label="Signal">
          {["Steady", "Spike", "Data gap"].map((s, i) => (
            <button key={s} aria-pressed={mode === i} onClick={() => choose(i)}>
              {s}
            </button>
          ))}
        </nav>
      </div>
      <div className="story">
        <section className="map">
          <div className="line">
            <h2>
              <Icon name="pulse" />
              Commit rate
            </h2>
            <small>12:05 UTC</small>
          </div>
          <strong className="big">
            {values[20]} <span>commits/s</span>
          </strong>
          <svg
            viewBox="0 0 740 295"
            role="img"
            aria-label="Twenty previous rates, the current observation and the next estimate"
          >
            {[0, 10, 20, 30].map((n) => (
              <g key={n}>
                <text x="0" y={y(n) + 5} fill="var(--sub)">
                  {n}
                </text>
                <path
                  d={`M35 ${y(n)}H730`}
                  stroke="var(--grid)"
                  strokeDasharray="4 6"
                />
              </g>
            ))}
            {result && (
              <g stroke="var(--blue)" strokeWidth="3">
                <path
                  d={`M655 ${y(result.expected)}L720 ${y(result.next)}`}
                  strokeDasharray="5 5"
                />
                <circle cx="720" cy={y(result.next)} r="6" fill="var(--card)" />
              </g>
            )}
            {rows.map((r, i) => {
              const x = 40 + 32 * i;
              return r.commits_per_s == null ? (
                <text
                  key={i}
                  x={x}
                  y="148"
                  textAnchor="middle"
                  fill="var(--orange)"
                >
                  gap
                </text>
              ) : (
                <g key={i} color={i === 20 ? "var(--orange)" : "var(--mint)"}>
                  {i > 0 && rows[i - 1].commits_per_s != null && (
                    <path
                      d={`M${x - 32} ${y(values[i - 1])}L${x} ${y(values[i])}`}
                      stroke="currentColor"
                      strokeWidth="3"
                    />
                  )}
                  <circle
                    cx={x}
                    cy={y(values[i])}
                    r={i === 20 ? 7 : 4}
                    fill="currentColor"
                  />
                </g>
              );
            })}
            <text x="34" y="289" fill="var(--sub)">
              12:00
            </text>
            <text x="663" y="289" fill="var(--sub)">
              12:05
            </text>
          </svg>
          <p>
            Mint · prior rates　 Orange · observed　 Blue · projection when
            available
          </p>
        </section>
        <section className="narrative" aria-live="polite">
          <h2>
            <Icon name="spark" />
            Robust trend
          </h2>
          <h3>
            {!result
              ? "Forecast withheld"
              : result.anomaly
                ? "Unusual value"
                : "Within trend"}
          </h3>
          <p>
            {!result
              ? "A rate is missing. Filling it with zero could manufacture an anomaly."
              : "The model fits 20 preceding observations and holds out the latest value. Switch between Steady and Spike to see why the forecast stays the same."}
          </p>
          <div className="line stat">
            Expected now<b>{result?.expected.toFixed(2) ?? "—"}</b>
          </div>
          <div className="line stat">
            Alert tolerance
            <b>{result ? "± " + result.tolerance.toFixed(2) : "—"}</b>
          </div>
          <div className="line stat">
            Next 15 seconds<b>{result?.next.toFixed(2) ?? "—"}</b>
          </div>
          <p>
            Theil–Sen trend · Heuristic threshold. An outlier alone cannot
            identify the cause.
          </p>
        </section>
      </div>
    </>
  );
}

export function AccessDemo() {
  const [scope, setScope] = useState(0);
  return (
    <>
      <div className="line intro">
        <div>
          <h1>Who can see each database?</h1>
          <p>Access policy simulation · No login or credentials</p>
        </div>
      </div>
      <section>
        <h2>
          <Icon name="lock" />
          Account scope
        </h2>
        <div className="controls">
          {["Both databases", "PostgreSQL only", "MySQL only", "Revoked"].map(
            (s, i) => (
              <button
                key={s}
                aria-pressed={scope === i}
                onClick={() => setScope(i)}
              >
                {s}
              </button>
            ),
          )}
        </div>
        <div className="policy" aria-live="polite">
          <div className="account">
            <Icon name="lock" />
            <strong>Analyst</strong>
            <span>{scope === 3 ? "Token revoked" : "Valid token"}</span>
          </div>
          <svg
            viewBox="0 0 280 200"
            aria-hidden="true"
            preserveAspectRatio="none"
          >
            {[0, 1].map((i) => {
              const allowed = scope === 0 || i + 1 === scope;
              const y = i ? 150 : 50;
              return (
                <g key={i} color={allowed ? "var(--mint)" : "var(--orange)"}>
                  <path
                    d={`M0 100H70C150 100 130 ${y} 210 ${y}H280`}
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeDasharray={allowed ? "" : "6 6"}
                  />
                  <circle cx="210" cy={y} r="5" fill="currentColor" />
                </g>
              );
            })}
          </svg>
          <div>
            {["PostgreSQL", "MySQL"].map((engine, i) => (
              <div
                className={
                  "database " +
                  (scope === 0 || i + 1 === scope ? "" : "blocked")
                }
                key={engine}
              >
                <h2>
                  <Icon name="db" />
                  {engine}
                </h2>
                <b>
                  {scope === 3
                    ? "401 · Sign-in required"
                    : scope === 0 || i + 1 === scope
                      ? "200 · Allowed"
                      : "403 · Access denied"}
                </b>
              </div>
            ))}
          </div>
        </div>
        <p>
          In the local workspace, an operator issues and revokes accounts
          offline. Every telemetry request checks the account’s scope. These
          simulated responses illustrate authorization with healthy databases.
          They do not restrict public examples.
        </p>
      </section>
    </>
  );
}
