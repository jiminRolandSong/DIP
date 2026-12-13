import { createRoot } from "react-dom/client";
import { useState } from "react";
import { Facts, Summary } from "./summary";

const cases = {
  possible_lock_contention: {
    name: "Lock contention",
    rate: 2,
    mean: 32,
    check:
      "Repeat without the lock holder and compare the same group. A slow disk can also extend individual calls.",
  },
  volume: {
    name: "Volume surge",
    rate: 6,
    mean: 8,
    check:
      "Compare request counts with the previous window. More users and client retries can both increase calls.",
  },
  slowdown: {
    name: "Slower calls",
    rate: 2,
    mean: 32,
    check:
      "Compare data distribution and I/O under the same load. Short lock waits may fall between samples.",
  },
};
type Scenario = keyof typeof cases;
function metrics(rate: number, mean: number, seconds: number, waits: number) {
  return {
    calls: rate * seconds,
    calls_per_s: rate,
    seconds,
    execution_ms: rate * mean * seconds,
    execution_ms_per_s: rate * mean,
    mean_ms: mean,
    lock_samples: waits,
  };
}
function Demo() {
  const [key, select] = useState<Scenario>("possible_lock_contention");
  const { rate, mean, check } = cases[key];
  const lock = key === "possible_lock_contention";
  const base = metrics(2, 8, 300, 0),
    current = metrics(rate, mean, 60, lock ? 2 : 0);
  const evidence: Facts["evidence"] = Array.from({ length: 25 }, (_, i) => ({
    sample_id: "demo-" + String(i + 1).padStart(2, "0"),
    slot_utc: new Date(Date.UTC(2026, 0, 1, 12, 0, i * 15)).toISOString(),
    window: i < 20 ? "baseline" : i === 20 ? "boundary" : "current",
    lock_wait_count: lock && (i === 21 || i === 22) ? 1 : 0,
  }));
  const series = evidence
    .slice(1)
    .map((_, i) =>
      i < 20 ? [14, 18, 16, 16][i % 4] : current.execution_ms_per_s,
    );
  return (
    <>
      <header>
        <div className="line">
          <b>
            <i>▂▆▄</i> DIP
          </b>
          <span>Synthetic demo　 /　 PostgreSQL</span>
        </div>
      </header>
      <main>
        <div className="line">
          <div>
            <h1>Query investigation</h1>
            <p>01 Jan 2026 · 12:00–12:06 UTC · One simulated query group</p>
          </div>
          <nav aria-label="Incident">
            {(Object.keys(cases) as Scenario[]).map((k) => (
              <button
                key={k}
                aria-pressed={key === k}
                onClick={() => select(k)}
              >
                {cases[k].name}
              </button>
            ))}
          </nav>
        </div>
        <section>
          <div className="line">
            <h2>Execution time per second</h2>
            <b>+{current.execution_ms_per_s - base.execution_ms_per_s} ms/s</b>
          </div>
          <svg
            viewBox="0 0 960 165"
            className="bars"
            role="img"
            aria-label={`Baseline 16 ms per second, current ${current.execution_ms_per_s} ms per second`}
          >
            {[0, 1, 2, 3, 4].map((i) => (
              <path
                key={i}
                stroke="#d8e4e5"
                strokeDasharray="4 5"
                d={`M0 ${160 - i * 36}H960`}
              />
            ))}
            {series.map((v, i) => (
              <rect
                key={i}
                x={i * 40 + 3}
                y={160 - v * 2.2}
                height={v * 2.2}
                width="33"
                rx="4"
                fill={i < 20 ? "#3c9088" : "#df733c"}
              >
                <title>
                  {evidence[i + 1].slot_utc.slice(11, 19)} · {v} ms/s
                </title>
              </rect>
            ))}
          </svg>
          <div className="line">
            <span>Baseline · 5 minutes</span>
            <span>Current · 1 minute</span>
          </div>
        </section>
        <div className="cards">
          <section>
            <h2>Window comparison</h2>
            <table>
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Baseline</th>
                  <th>Current</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["Calls", 600, current.calls],
                  ["Calls/s", 2, rate],
                  ["Mean ms", 8, mean],
                  ["Lock samples", 0, current.lock_samples],
                  ["Execution ms/s", 16, current.execution_ms_per_s],
                ].map(([k, b, c]) => (
                  <tr key={k}>
                    <td>{k}</td>
                    <td>{b}</td>
                    <td>{c}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details>
              <summary>Inspect 25 samples</summary>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>UTC</th>
                      <th>Exec ms/s</th>
                      <th>Waits</th>
                    </tr>
                  </thead>
                  <tbody>
                    {evidence.map((e, i) => (
                      <tr key={i}>
                        <td>{e.sample_id}</td>
                        <td>{e.slot_utc.slice(11, 19)}</td>
                        <td>{series[i - 1] ?? "—"}</td>
                        <td>{e.lock_wait_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </section>
          <section>
            <h2>Finding · Rule v1</h2>
            <Summary
              key={key}
              finding={{
                rule_code: key,
                evidence,
                details: { baseline: base, current },
              }}
            />
            <h3>Next check</h3>
            <p>{check}</p>
          </section>
        </div>
        <footer>
          <p>
            Static example · No database connection. Optional AI selects
            verified wording using an installed browser model.
          </p>
          <a href="https://github.com/jiminRolandSong/DIP">
            View DIP on GitHub ↗
          </a>
        </footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<Demo />);
