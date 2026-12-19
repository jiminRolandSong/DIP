import { Copilot } from "./copilot";
import { outlook } from "./outlook";
import { PlanLab } from "./plan";
import { Header, Icon } from "./chrome";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import {
  fmt,
  get,
  label,
  pages,
  S,
  Span,
  span,
  stamp,
  time,
  useRead,
} from "./data";
import { Selection, Detail } from "./detail";

function Health() {
  const { data: h, error } = useRead(
    (s) => get<S["Health"]>("health", s),
    true,
  );
  if (!h) return <p role="status">{error || "Checking collector…"}</p>;
  const last = h.last_failure;
  return (
    <section aria-label="Live freshness">
      {h.multi_engine && (
        <div className="line">
          <nav aria-label="Database">
            {h.targets?.includes("primary") && <a href="/">PostgreSQL</a>}{" "}
            {h.targets?.includes("mysql") && <a href="/mysql/">MySQL 8.4</a>}
          </nav>
          <b>{h.capabilities?.engine}</b>
        </div>
      )}
      {h.capabilities?.engine === "mysql" && (
        <p>
          Server-wide explicit COMMIT and ROLLBACK statements only. Digests
          cover the synthetic lab schema. Session and wait metrics are
          unavailable.
        </p>
      )}
      <div className="line">
        <h2>
          <Icon name="db" /> Collector{" "}
          <small className={h.ready ? "ok" : "warn"}>
            {h.ready ? "● Ready" : "● Degraded"}
          </small>
        </h2>
        <span>
          Target {h.target} · Store {h.repository} ·{" "}
          {h.capabilities?.scope || "unknown"} scope
        </span>
      </div>
      {h.multi_engine && <Copilot />}
      <div className="families">
        {(
          [
            "transactions",
            "activity",
            "statements",
            "wait_attribution",
          ] as const
        ).map((k) => {
          const f = h.freshness?.[k],
            status = h.capabilities?.[k] || "unavailable";
          return (
            <div key={k}>
              <b>{label(k)}</b>
              <strong
                className={
                  status === "available" && f && !f.stale ? "ok" : "warn"
                }
              >
                {status}
                {f?.stale ? " · stale" : !f ? " · unknown" : ""}
              </strong>
              <span>
                {f?.last_success
                  ? stamp(f.last_success) + " UTC"
                  : "No success recorded"}
              </span>
            </div>
          );
        })}
      </div>
      <span>
        {h.failure_count} failures · Latest failure{" "}
        {last
          ? String(last.reason) + " at " + stamp(String(last.at)) + " UTC"
          : "—"}{" "}
        · Live check every 15s
      </span>
    </section>
  );
}
const series = {
  commits_per_s: "Commits/s",
  rollbacks_per_s: "Rollbacks/s",
  active_count: "Active sessions",
  lock_wait_count: "Lock waits",
};
function Trends({ data, range }: { data: S["Page"]; range: Span }) {
  const [key, pick] = useState<keyof typeof series>("commits_per_s");
  const [cursor, inspect] = useState<number>();
  const start = Date.parse(range.from),
    end = Date.parse(range.to);
  const rows = data.items,
    peak = Math.max(0, ...rows.map((r) => r[key] ?? 0));
  const latest = rows.find((r) => Date.parse(r.slot_utc) === end);
  const signal = outlook(rows, end, key);
  const slot = cursor ?? end;
  const active = rows.find((r) => Date.parse(r.slot_utc) === slot);
  const points = rows.filter((r) => r[key] != null);
  const x = (r: S["Metric"]) =>
    (1000 * (Date.parse(r.slot_utc) - start)) / (end - start);
  const y = (r: S["Metric"]) => 156 - (145 * r[key]!) / (peak || 1);
  // Keep each area separate so the fill cannot bridge missing observations.
  const segments: { first: number; path: string }[] = [];
  points.forEach((r, i) => {
    const xy = x(r) + " " + y(r);
    if (
      !i ||
      Date.parse(r.slot_utc) - Date.parse(points[i - 1].slot_utc) !== 15000
    )
      segments.push({ first: x(r), path: "M" + xy });
    else segments[segments.length - 1].path += "L" + xy;
  });
  return (
    <section>
      <div className="line">
        <h2>
          <Icon name="pulse" /> Database trends
        </h2>
        <span>
          {data.available_slots} / {data.expected_slots} transaction slots
        </span>
      </div>
      <div className="series">
        {(Object.keys(series) as (keyof typeof series)[]).map((k) => (
          <button key={k} aria-pressed={key === k} onClick={() => pick(k)}>
            {series[k]} <b>{fmt(latest?.[k])}</b>
          </button>
        ))}
      </div>
      <div className="line outlook">
        {signal ? (
          <>
            <b className={signal.anomaly ? "warn" : "ok"}>
              {signal.anomaly ? "Unusual value" : "Within trend"}
            </b>
            <span>
              {series[key]} · Expected {fmt(signal.expected)} ±{" "}
              {fmt(signal.tolerance)} · Next 15s estimate {fmt(signal.next)}
            </span>
            <small>20-slot robust trend · heuristic threshold</small>
          </>
        ) : (
          <span>
            Forecast needs 21 continuous, valid samples ending at the snapshot.
          </span>
        )}
      </div>
      {points.length ? (
        <>
          <div className="inspection">
            {time(new Date(slot).toISOString())} UTC · {series[key]}{" "}
            <b>{fmt(active?.[key])}</b>
          </div>
          <div className="plot">
            <span>{fmt(peak)}</span>
            <svg
              onPointerMove={(e) => {
                const r = e.currentTarget.getBoundingClientRect();
                const step = Math.round(
                  (((e.clientX - r.left) / r.width) * (end - start)) / 15000,
                );
                inspect(Math.min(end, start + Math.max(1, step) * 15000));
              }}
              onPointerLeave={() => inspect(undefined)}
              role="img"
              aria-label={series[key] + " over time"}
              viewBox="0 0 1000 165"
              preserveAspectRatio="none"
            >
              {[11, 47, 83, 119, 156].map((v) => (
                <path
                  key={v}
                  d={`M0 ${v}H1000`}
                  stroke="var(--grid)"
                  strokeDasharray="4 4"
                />
              ))}
              <defs>
                <linearGradient id="history" x2="0" y2="1">
                  <stop stopColor="var(--mint)" stopOpacity=".28" />
                  <stop offset="1" stopColor="var(--mint)" stopOpacity=".01" />
                </linearGradient>
              </defs>
              {segments.map(({ first, path }, i) => {
                return (
                  <g key={i}>
                    <path
                      d={path + " V156 H" + first + "Z"}
                      fill="url(#history)"
                    />
                    <path
                      d={path}
                      fill="none"
                      stroke="var(--mint)"
                      strokeWidth="2.5"
                      vectorEffect="non-scaling-stroke"
                    />
                  </g>
                );
              })}
              {active && (
                <path
                  d={`M${x(active)} 0V156`}
                  stroke="var(--text)"
                  opacity=".4"
                />
              )}
              {points.map((r) => (
                <circle
                  key={r.slot_utc}
                  cx={x(r)}
                  cy={y(r)}
                  r={r === active ? 5 : points.length > 75 ? 1 : 3}
                  fill="var(--mint)"
                >
                  <title>
                    {time(r.slot_utc)} · {fmt(r[key])}
                  </title>
                </circle>
              ))}
            </svg>
          </div>
          <div className="line">
            {[0, 0.25, 0.5, 0.75, 1].map((i) => (
              <span key={i}>
                {time(new Date(start + (end - start) * i).toISOString())}
              </span>
            ))}
          </div>
        </>
      ) : (
        <p>No usable samples for {series[key]}.</p>
      )}
      <details>
        <summary>
          {points.length} usable points · Inspect samples and gaps
        </summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>UTC</th>
                <th>{series[key]}</th>
                <th>Quality</th>
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: data.expected_slots }, (_, i) => {
                const t = start + (i + 1) * 15000,
                  r = rows.find((v) => Date.parse(v.slot_utc) === t);
                return (
                  <tr key={i}>
                    <td>{time(new Date(t).toISOString())}</td>
                    <td>{fmt(r?.[key])}</td>
                    <td>
                      {!r
                        ? "gap"
                        : key.endsWith("_per_s")
                          ? r.rate_reason || "available"
                          : String(r.quality.activity)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
function Snapshot({ range }: { range: Span }) {
  const { data, error } = useRead((s) =>
    Promise.all([
      pages("metrics", range, s),
      pages("queries", range, s),
      pages("findings", range, s),
    ]),
  );
  const [selection, select] = useState<Selection>();
  if (!data) return <p role="status">{error || "Loading snapshot…"}</p>;
  const [metrics, q, reports] = data;
  const hits = reports.items.flatMap((r) =>
    r.findings.map((h) => ({ ...h, end: r.end_at })),
  );
  return (
    <>
      <Trends data={metrics} range={range} />
      <div className="lower">
        <section>
          <h2>
            <Icon name="bars" /> Tracked queries
          </h2>
          <p>
            Ranked by execution time · {q.excluded_groups} excluded · Δ vs prior
            5 min
          </p>
          {q.items.length ? (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Group</th>
                    <th>Exec ms</th>
                    <th>Calls</th>
                    <th>Calls/s</th>
                    <th>Mean ms</th>
                    <th>Δ ms/s</th>
                  </tr>
                </thead>
                <tbody>
                  {q.items.map((r) => (
                    <tr key={r.group_id}>
                      <td>
                        <button
                          className="link"
                          title={r.group_id}
                          onClick={() =>
                            select({ kind: "queries", id: r.group_id })
                          }
                        >
                          {r.group_id.slice(0, 8)} ↗
                        </button>
                      </td>
                      {[r.execution_ms, r.calls, r.calls_per_s, r.mean_ms].map(
                        (v, i) => (
                          <td key={i}>{fmt(v)}</td>
                        ),
                      )}
                      <td>
                        {r.comparison
                          ? fmt(r.comparison.change_ms_per_s)
                          : label(r.baseline_reason || "unknown")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No comparable groups · {label(q.reason || "empty window")}</p>
          )}
        </section>
        <section>
          <div className="line">
            <h2>
              <Icon name="scan" /> Findings
            </h2>
            <small>{hits.length}</small>
          </div>
          {hits.map((h) => (
            <button
              className="hit"
              key={h.id}
              onClick={() => select({ kind: "findings", id: h.id })}
            >
              <b>{label(h.rule_code)} ↗</b>
              <span>
                {time(h.end)} · {h.group_id.slice(0, 8)}
              </span>
            </button>
          ))}
          {!hits.length && (
            <p>
              {reports.items.length
                ? "No findings in this window"
                : "No assessments recorded"}
            </p>
          )}
          <details open={!hits.length}>
            <summary>Assessments ({reports.items.length})</summary>
            <div className="scroll">
              {reports.items.map((r) => (
                <p key={r.id}>
                  {time(r.end_at)} · {label(r.result.status)}{" "}
                  {r.result.reason && "· " + label(r.result.reason)}
                </p>
              ))}
            </div>
          </details>
        </section>
      </div>
      {selection && (
        <Detail
          selection={selection}
          range={range}
          close={() => select(undefined)}
        />
      )}
    </>
  );
}
function App() {
  const pinned = Number(/^#end=(\d{10})$/.exec(location.hash)?.[1]) * 1000;
  const initial = pinned <= Date.now() ? 1 : 15;
  const [minutes, setMinutes] = useState(initial);
  const [range, setRange] = useState(() =>
    span(initial, initial === 1 ? pinned : undefined),
  );
  const [revision, reset] = useState(0);
  const hosted = document.body.dataset.portal === "true";
  const [live, setLive] = useState(hosted && initial !== 1);
  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      if (
        document.querySelector(
          "dialog[open], .story-data > section details[open], .story-data :focus",
        )
      ) {
        setLive(false);
        return;
      }
      setRange(span(minutes));
      reset((n) => n + 1);
    }, 15000);
    return () => window.clearInterval(timer);
  }, [live, minutes]);
  useEffect(() => {
    if (!hosted) return;
    const restore = (e: PageTransitionEvent) => {
      if (e.persisted) location.reload();
    };
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, [hosted]);
  function change(m: number, end?: number) {
    if (end !== undefined) setLive(false);
    history.replaceState(null, "", location.pathname);
    setMinutes(m);
    setRange(span(m, end));
    reset((v) => v + 1);
  }
  return (
    <>
      <Header hosted={hosted} />
      <main>
        <div className="line">
          <h1>Database overview</h1>
          <div className="controls">
            {[1, 5, 15, 60].map((m) => (
              <button
                key={m}
                aria-pressed={minutes === m}
                onClick={() => change(m)}
              >
                {m === 60 ? "1h" : m + "m"}
              </button>
            ))}
            <button
              aria-label="Previous window"
              onClick={() => change(minutes, Date.parse(range.from))}
            >
              ←
            </button>
            <button
              aria-label="Next window"
              disabled={Date.parse(range.to) + minutes * 60000 > Date.now()}
              onClick={() =>
                change(minutes, Date.parse(range.to) + minutes * 60000)
              }
            >
              →
            </button>
            {hosted && (
              <button
                aria-pressed={live}
                onClick={() => {
                  if (!live) change(minutes);
                  setLive(!live);
                }}
              >
                {live ? "Pause live" : "Go live"}
              </button>
            )}
            <button className="refresh" onClick={() => change(minutes)}>
              ↻ Latest
            </button>
          </div>
        </div>
        <p>
          {live ? "Live · 15s" : "Snapshot"} · {stamp(range.from)} –{" "}
          {stamp(range.to)} UTC · — unavailable
        </p>
        <Health key={hosted ? "hosted" : "health" + revision} />
        {location.pathname.startsWith("/mysql/") && <PlanLab />}
        <div className="story-data">
          <Snapshot key={revision} range={range} />
        </div>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
