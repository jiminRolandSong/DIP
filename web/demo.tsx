import { AgentReplay, Benchmarks } from "./demo/investigations";
import { Header, Icon } from "./chrome";
import { Trends, signals } from "./trend";
import { createRoot } from "react-dom/client";
import { useState, useEffect } from "react";
import { Facts, Summary } from "./summary";

import { IndexLab, Forecast, AccessDemo } from "./demo/labs";
const pages = [
  ["incidents", "PostgreSQL", "pulse"],
  ["index", "MySQL", "db"],
  ["forecast", "Forecast", "bars"],
  ["access", "Access", "lock"],
  ["agents", "Agents", "pulse"],
  ["benchmarks", "Benchmarks", "bars"],
] as const;
const selected = () =>
  Math.max(
    0,
    pages.findIndex(([id]) => location.hash === "#" + id),
  );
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
function windowSummary(
  rate: number,
  mean: number,
  seconds: number,
  waits: number,
) {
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
  const [tab, change] = useState(selected);
  useEffect(() => {
    const route = () => {
      change(selected());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  const [key, select] = useState<Scenario>("possible_lock_contention");
  const { rate, mean, check } = cases[key];
  const lock = key === "possible_lock_contention";
  const base = windowSummary(2, 8, 300, 0),
    current = windowSummary(rate, mean, 60, lock ? 2 : 0);
  const evidence: Facts["evidence"] = Array.from({ length: 25 }, (_, i) => ({
    sample_id: "demo-" + String(i + 1).padStart(2, "0"),
    slot_utc: new Date(Date.UTC(2026, 0, 1, 12, 0, i * 15)).toISOString(),
    window: i < 20 ? "baseline" : i === 20 ? "boundary" : "current",
    lock_wait_count: lock && (i === 21 || i === 22) ? 1 : 0,
  }));
  const metrics = signals(rate, mean, lock);
  const series = metrics[0].values;
  return (
    <>
      <Header demo />
      <main className="demo">
        <div className="workspace">
          <div className="edition">
            <strong>DIP 2.0</strong> / Interactive lab
          </div>
          <nav aria-label="Workspace">
            {pages.map(([id, title, icon], i) => (
              <a
                key={id}
                href={"#" + id}
                aria-current={tab === i ? "page" : undefined}
              >
                <Icon name={icon} />
                {title}
              </a>
            ))}
          </nav>
        </div>
        {tab === 1 ? (
          <IndexLab />
        ) : tab === 2 ? (
          <Forecast />
        ) : tab === 3 ? (
          <AccessDemo />
        ) : tab === 4 ? (
          <AgentReplay />
        ) : tab === 5 ? (
          <Benchmarks />
        ) : (
          <>
            <div className="line intro">
              <div>
                <h1>Why did execution time rise?</h1>
                <p>
                  <Icon name="db" /> PostgreSQL · Query group 01 · 12:00–12:06
                  UTC
                </p>
              </div>
              <nav aria-label="Incident">
                {(Object.keys(cases) as Scenario[]).map((k) => (
                  <button
                    key={k}
                    aria-pressed={key === k}
                    onClick={() => select(k)}
                  >
                    <Icon
                      name={
                        k === "volume"
                          ? "bars"
                          : k === "slowdown"
                            ? "clock"
                            : "lock"
                      }
                    />
                    {cases[k].name}
                  </button>
                ))}
              </nav>
            </div>
            <div className="story">
              <Trends metrics={metrics} />
              <section className="diagnosis">
                <div className="line">
                  <h2>
                    <Icon name="scan" /> Diagnosis
                  </h2>
                  <small>Rule v1</small>
                </div>
                <h3>{lock ? "Possible lock contention" : cases[key].name}</h3>
                <Summary
                  key={key}
                  finding={{
                    rule_code: key,
                    evidence,
                    details: { baseline: base, current },
                  }}
                />
                <div className="coach">
                  <h4>
                    <Icon name="spark" /> DBA Copilot · Rule preview
                  </h4>
                  <p>{check}</p>
                  <details key={key}>
                    <summary>What changed?</summary>
                    <p>
                      Execution time rose from 16 to {rate * mean} ms/s.{" "}
                      {rate === 2
                        ? "The call rate stayed at 2/s. Mean duration increased fourfold."
                        : "The call rate tripled while mean duration stayed at 8 ms."}{" "}
                      Compare the windows below.
                    </p>
                  </details>
                </div>
              </section>
            </div>
            <div className="explore">
              <a href="#agents">
                <Icon name="pulse" />
                <div>
                  Replay an agent outage{" "}
                  <p>Five missed heartbeats. Can the history recover?</p>
                </div>
                <span aria-hidden="true">→</span>
              </a>
              <a href="#benchmarks">
                <Icon name="bars" />
                <div>
                  Inspect the benchmark results{" "}
                  <p>6,932 transactions. Why did the counter stay at zero?</p>
                </div>
                <span aria-hidden="true">→</span>
              </a>
            </div>
            <section className="comparison">
              <div className="line">
                <h2>Window comparison</h2>
                <span>25 samples · One query group</span>
              </div>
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
          </>
        )}
        <footer>
          <p>
            Fixed examples and lab results · No database connection. Optional AI
            runs in your browser.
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
