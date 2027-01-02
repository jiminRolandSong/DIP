import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import { Icon } from "../chrome";

export const EVERY = 15000; // The agent samples every 15 seconds. Faster reads add nothing.

export type Tone = "clear" | "volume" | "slower" | "lock" | "unknown";
// Age, active, waits, commits/s, rollbacks/s, mean ms, rule codes.
export type Point = [
  number,
  number | null,
  number | null,
  number | null,
  number | null,
  number | null,
  string[] | null,
];
// Local number, calls/s, execution ms/s, mean ms, sampled lock waits.
type Query = [number, number, number, number, number];
// Seconds since the first and last detection, code, local query number,
// calls/s and mean ms before and during, sampled lock waits.
export type Incident = [
  number,
  number,
  "lock" | "slower" | "volume",
  number,
  number,
  number,
  number,
  number,
  number | null,
];
// Seconds since the heartbeats around a silence, samples recovered, expected.
export type Outage = [number, number, number, number];
export type View = import("./measured").Extra & {
  quiet?: number; // Consecutive verified zero-call intervals, capped at four.
  clock?: "relative" | "unstable";
  heartbeat: number | null;
  agent: [string, number, number, boolean] | null;
  points: Point[];
  schedule: [string, number] | null;
  queries?: Query[]; // An older gateway does not send a ranking or the logs.
  since?: number | null;
  incidents?: Incident[];
  // Newest incidents first: age of the strongest window's end, then calls/s,
  // execution ms/s and sampled lock waits for its 24 intervals.
  details?: [number, [number, number, number | null][]][];
  outages?: Outage[];
};
export type Reading = {
  view: View;
  offline: boolean;
  reads: number;
  at: number; // When the reading arrived. Ages count back from here.
};
const EMPTY: View = {
  heartbeat: null,
  agent: null,
  points: [],
  schedule: null,
};

export const FINDINGS: Record<
  Tone,
  { title: string; label: string; why: string; next?: string }
> = {
  lock: {
    title: "Possible lock contention",
    label: "Slower with lock waits",
    why: "Calls got slower while sessions waited on locks. A sampled wait does not name the blocker.",
    next: "Repeat without the lock holder and compare the same query group.",
  },
  slower: {
    title: "Statements got slower",
    label: "Slower",
    why: "The same query takes at least twice as long as in the previous five minutes.",
    next: "Compare data distribution and storage latency under the same load.",
  },
  volume: {
    title: "More calls, same speed",
    label: "More calls",
    why: "The call rate at least doubled while the time per call stayed level.",
    next: "Check request counts and client retries.",
  },
  clear: {
    title: "No significant change",
    label: "No change",
    why: "The last minute matches the previous five.",
  },
  unknown: {
    title: "Not enough evidence",
    label: "Not enough evidence",
    why: "The rules need six minutes of continuous samples with enough calls.",
  },
};
const PHASES: Record<string, string> = {
  baseline: "Baseline",
  surge: "Transaction surge",
  latency: "Heavier query",
  contention: "Lock contention",
  recovery: "Recovery",
  idle: "Idle",
};
// The default calendar of dip/schedule.py, in minutes from a UTC multiple of 40.
const CALENDAR: [string, number][] = [
  ["baseline", 8],
  ["surge", 2],
  ["recovery", 6],
  ["latency", 2],
  ["recovery", 6],
  ["contention", 2],
  ["recovery", 6],
  ["idle", 8],
];
const PHASE_TONE: Record<string, Tone> = {
  surge: "volume",
  latency: "slower",
  contention: "lock",
};

export const toneOf = (codes: string[] | null | undefined): Tone =>
  !codes
    ? "unknown"
    : ((["lock", "slower", "volume"] as const).find((c) => codes.includes(c)) ??
      "clear");
export const show = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "—" : value.toFixed(digits);
export const ago = (seconds: number) =>
  seconds < 60
    ? seconds + " s ago"
    : Math.floor(seconds / 60) +
      " min " +
      String(seconds % 60).padStart(2, "0") +
      " s ago";

const percent = (part: number, whole: number) => {
  const value = whole ? (100 * part) / whole : 0;
  return value > 0 && value < 1 ? "<1%" : Math.round(value) + "%";
};

const METRICS = [
  { id: "tps", field: 3, name: "Transactions", unit: "/s", digits: 1 },
  { id: "mean", field: 5, name: "Mean statement", unit: "ms", digits: 1 },
  { id: "active", field: 1, name: "Active sessions", unit: "", digits: 0 },
  { id: "waits", field: 2, name: "Waiting on locks", unit: "", digits: 0 },
] as const;
type Metric = (typeof METRICS)[number];

/** Reads only while a live page is open in a visible tab. */
export function useFeed(url: string, on: boolean): Reading {
  const [state, set] = useState<Reading>({
    view: EMPTY,
    offline: false,
    reads: 0,
    at: 0,
  });
  const previous = useRef(-Infinity);
  useEffect(() => {
    if (!on) return;
    let timer = 0;
    let failures = 0;
    let stopped = false;
    async function poll() {
      clearTimeout(timer);
      if (document.hidden || stopped) return; // visibilitychange resumes.
      previous.current = performance.now();
      let view = EMPTY;
      try {
        const response = await fetch(url, {
          credentials: "omit",
          signal: AbortSignal.timeout(8000),
        });
        if (!response.ok) throw Error();
        view = await response.json();
        failures = 0;
      } catch {
        failures++;
      }
      if (stopped) return;
      const offline = failures > 0;
      set(({ reads }) => ({
        view,
        offline,
        reads: reads + 1,
        at: Date.now(),
      }));
      // Back off to a minute during an outage or an exhausted daily quota.
      clearTimeout(timer);
      timer = window.setTimeout(
        poll,
        EVERY * Math.min(4, 2 ** Math.max(0, failures - 1)),
      );
    }
    const visible = () => {
      clearTimeout(timer);
      if (!document.hidden)
        timer = window.setTimeout(
          poll,
          Math.max(0, previous.current + EVERY - performance.now()),
        );
    };
    document.addEventListener("visibilitychange", visible);
    visible(); // Changing pages does not add a read.
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [url, on]);
  return state;
}

export function statusOf({
  view: { heartbeat, points },
  offline,
  reads,
}: Reading) {
  const latest = points.at(-1);
  if (offline) return "Connection lost";
  if (!reads) return "Connecting";
  if (!latest) return "Waiting for samples";
  if (latest[0] >= 45) return "Stale sample";
  if (heartbeat === null || heartbeat >= 45) return "Heartbeat delayed";
  if (latest[1] !== null) return "Live";
  return latest[3] !== null ? "Live, limited access" : "Activity unavailable";
}

/** The next round value above the peak that also halves cleanly. */
function ceiling(peak: number) {
  if (peak <= 1) return 1;
  const unit = 10 ** Math.floor(Math.log10(peak));
  return [1, 2, 4, 6, 8, 10].map((n) => n * unit).find((n) => n >= peak)!;
}

function measure(p: Point | undefined, m: Metric) {
  if (!p) return null;
  if (m.id === "tps")
    return p[3] === null || p[4] === null ? null : p[3] + p[4];
  return p[m.field];
}

function Scope({
  minutes,
  points,
  metric,
  chosen,
  choose,
  empty,
}: {
  minutes: number;
  points: Point[];
  metric: Metric;
  chosen: number | null;
  choose: (index: number | null) => void;
  empty: string;
}) {
  const SPAN = minutes * 60;
  const value = (p: Point) => measure(p, metric);
  const x = (p: Point) => (1000 * (SPAN - Math.min(SPAN, p[0]))) / SPAN;
  const known = points.flatMap((p) => value(p) ?? []);
  const max = ceiling(Math.max(0, ...known));
  const y = (v: number) => 292 - (284 * v) / max;
  // One path per run of equal findings. A missing reading ends the run.
  const runs: { tone: Tone; points: Point[] }[] = [];
  points.forEach((p, i) => {
    const before = points[i - 1];
    if (value(p) === null) return;
    const tone = toneOf(p[6]);
    const joined = before && value(before) !== null && before[0] - p[0] <= 25;
    const run = runs.at(-1);
    if (joined && run?.tone === tone) run.points.push(p);
    else runs.push({ tone, points: joined ? [before, p] : [p] });
  });
  const line = (run: Point[]) =>
    run.map((p, i) => (i ? "L" : "M") + x(p) + " " + y(value(p)!)).join("");
  const mark = chosen === null ? undefined : points[chosen];
  const latest = points.at(-1);
  const dot = mark ?? latest;

  function inspect(event: PointerEvent<SVGSVGElement>) {
    if (!points.length) return;
    const box = event.currentTarget.getBoundingClientRect();
    const at = (1000 * (event.clientX - box.left)) / box.width;
    let best = 0;
    points.forEach((p, i) => {
      if (Math.abs(x(p) - at) < Math.abs(x(points[best]) - at)) best = i;
    });
    choose(best);
  }
  function step(event: KeyboardEvent) {
    const end = points.length - 1;
    const now = chosen ?? end;
    const target = {
      ArrowLeft: Math.max(0, now - 1),
      ArrowRight: Math.min(end, now + 1),
      Home: 0,
      End: end,
    }[event.key];
    if (target === undefined || end < 0) return;
    event.preventDefault();
    choose(target);
  }
  return (
    <div className="scope">
      <div className="levels" aria-hidden="true">
        <span>{known.length ? max : ""}</span>
        <span>{known.length ? max / 2 : ""}</span>
        <span>{known.length ? 0 : ""}</span>
      </div>
      <div className="screen">
        <svg
          id={"scope-" + metric.id}
          viewBox="0 0 1000 300"
          preserveAspectRatio="none"
          role="slider"
          tabIndex={0}
          aria-label={metric.name + " over the last " + minutes + " minutes"}
          aria-valuemin={0}
          aria-valuemax={Math.max(0, points.length - 1)}
          aria-valuenow={chosen ?? Math.max(0, points.length - 1)}
          aria-valuetext={
            dot
              ? `${ago(dot[0])}, ${show(value(dot), metric.digits)} ${metric.unit}, ${FINDINGS[toneOf(dot[6])].label}`
              : empty
          }
          onPointerMove={inspect}
          onPointerDown={inspect}
          onPointerLeave={(e) => e.pointerType === "mouse" && choose(null)}
          onKeyDown={step}
          onBlur={() => choose(null)}
        >
          <defs>
            {(Object.keys(FINDINGS) as Tone[]).map((tone) => (
              <linearGradient
                key={tone}
                id={"fade-" + metric.id + "-" + tone}
                data-tone={tone}
                x2="0"
                y2="1"
              >
                <stop stopColor="var(--series)" stopOpacity=".32" />
                <stop offset="1" stopColor="var(--series)" stopOpacity="0" />
              </linearGradient>
            ))}
          </defs>
          {[8, 150, 292].map((at) => (
            <path key={at} className="rule" d={`M0 ${at}H1000`} />
          ))}
          {runs.map(({ tone, points: run }, i) => (
            <g key={i} data-tone={tone} className="run">
              {run.length > 1 && (
                <path
                  d={`${line(run)}V292H${x(run[0])}Z`}
                  fill={`url(#fade-${metric.id}-${tone})`}
                />
              )}
              <path
                className="trace"
                d={line(run) + (run.length > 1 ? "" : "h1")}
              />
            </g>
          ))}
          {mark && <path className="cursor" d={`M${x(mark)} 0V292`} />}
        </svg>
        {dot && value(dot) !== null && (
          <i
            className={mark ? "dot" : "dot now"}
            data-tone={toneOf(dot[6])}
            style={{
              left: x(dot) / 10 + "%",
              top: y(value(dot)!) / 3 + "%",
            }}
          />
        )}
        {!known.length && <span className="none">{empty}</span>}
      </div>
      <div className="findings" role="img" aria-label="Rule result over time">
        {points.map((p, i) =>
          x(p) < 15000 / SPAN ? null : (
            <i
              key={i}
              data-tone={toneOf(p[6])}
              data-on={chosen === i}
              style={{
                left: (x(p) - 15000 / SPAN) / 10 + "%",
                width: "calc(" + 1500 / SPAN + "% - 2px)",
              }}
            />
          ),
        )}
      </div>
      <div className="ticks" aria-hidden="true">
        <span>{minutes} min ago</span>
        <span>{minutes / 2} min ago</span>
        <span>Now</span>
      </div>
    </div>
  );
}

function ActivityWindow({
  points,
  minutes,
}: {
  points: Point[];
  minutes: number;
}) {
  const total = minutes * 4;
  const measured = points.filter((p) => p[5] !== null).length;
  const circle = 2 * Math.PI * 86;
  return (
    <section className="cycle">
      <h2>Statement activity</h2>
      <div className="ring">
        <svg viewBox="0 0 200 200" aria-hidden="true">
          <circle cx="100" cy="100" r="86" data-tone="unknown" />
          <circle
            cx="100"
            cy="100"
            r="86"
            data-tone="clear"
            data-on="true"
            transform="rotate(-90 100 100)"
            strokeDasharray={`${circle * Math.min(1, measured / total)} ${circle}`}
          />
        </svg>
        <div>
          <strong>
            {measured} {measured === 1 ? "interval" : "intervals"}
          </strong>
          <span>with a mean</span>
        </div>
      </div>
      <p>
        {points.length} samples received in the last {minutes} minutes. Quiet or
        incomplete intervals have no mean.
      </p>
    </section>
  );
}

function Cycle({ schedule }: { schedule: [string, number] }) {
  const [phase, left] = schedule;
  // Place the needle only while the known calendar agrees with the gateway.
  const total = CALENDAR.reduce((n, [, minutes]) => n + minutes, 0);
  const now = (Date.now() / 60000) % total;
  let from = 0;
  const arcs = CALENDAR.map(([name, minutes]) => {
    const arc = { name, minutes, from };
    from += minutes;
    return arc;
  });
  const here = arcs.find((a) => now < a.from + a.minutes)!;
  const agrees =
    here.name === phase &&
    Math.abs((here.from + here.minutes - now) * 60 - left) < 60;
  const circle = 2 * Math.PI * 86;
  return (
    <section className="cycle">
      <h2>Load schedule</h2>
      <div className="ring">
        <svg viewBox="0 0 200 200" aria-hidden="true">
          <g transform="rotate(-90 100 100)">
            {arcs.map(({ name, minutes, from: start }) => (
              <circle
                key={start}
                cx="100"
                cy="100"
                r="86"
                data-tone={PHASE_TONE[name] ?? "unknown"}
                data-on={agrees && start === here.from}
                strokeDasharray={`${(circle * minutes) / total - 4} ${circle}`}
                strokeDashoffset={(-circle * start) / total - 2}
              />
            ))}
            {agrees && (
              <path
                className="needle"
                d="M168 100H190"
                transform={`rotate(${(360 * now) / total} 100 100)`}
              />
            )}
          </g>
        </svg>
        <div>
          <strong id="phase">{PHASES[phase] ?? "Unknown"}</strong>
          <span id="next">{Math.ceil(left / 60)} min left</span>
        </div>
      </div>
      <p>
        The load generator repeats this plan every 40 minutes. It is a plan, not
        a measurement.
      </p>
    </section>
  );
}

function Ranking({
  queries,
  quiet,
}: {
  queries: Query[] | undefined;
  quiet: number;
}) {
  const total = queries?.reduce((n, q) => n + q[2], 0) ?? 0;
  const top = queries?.[0]?.[2] || 1;
  return (
    <section className="ranking">
      <div className="line">
        <h2>Where database time goes</h2>
        <span>Last minute</span>
      </div>
      {queries?.length ? (
        <ol>
          {queries.map(([id, calls, load, mean, waits]) => (
            <li key={id}>
              <b>Query {id}</b>
              <strong>{percent(load, total)}</strong>
              <svg
                viewBox="0 0 100 6"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <rect className="track" width="100" height="6" />
                <rect width={(100 * load) / top} height="6" />
              </svg>
              <span>
                {show(calls, 1)} calls/s ·{" "}
                {show(mean, mean < 0.1 ? 3 : mean < 100 ? 1 : 0)} ms each
                {waits > 0 && (
                  <em>
                    {waits} lock {waits === 1 ? "wait" : "waits"}
                  </em>
                )}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="none">
          {quiet === 4
            ? "No completed statements in the last minute."
            : queries
              ? "The ranking needs one minute of continuous samples."
              : "This gateway does not send a query ranking yet."}
        </p>
      )}
      <p>
        Share among the listed query groups. SQL text never leaves the agent.
      </p>
    </section>
  );
}

function Path({ view, recent }: { view: View; recent?: Point }) {
  const { heartbeat, agent } = view;
  const [state, queued, dropped, broken] = agent ?? [];
  const collection = !agent
    ? "—"
    : broken
      ? "Local queue failed"
      : state === "available"
        ? "Working"
        : state === "starting"
          ? "Starting"
          : "Database unavailable";
  const beating = heartbeat !== null && heartbeat < 45;
  return (
    <section className="path" data-flow={Boolean(recent && beating)}>
      <h2>How each sample gets here</h2>
      <ol>
        <li>
          <b>Synthetic workload</b>
          <span>
            {view.quiet
              ? "No recent completions"
              : recent?.[5] != null
                ? "Statements measured"
                : "Awaiting measurements"}
          </span>
        </li>
        <li>
          <b>PostgreSQL 18</b>
          <span>Private, no public port</span>
        </li>
        <li>
          <b>DIP agent</b>
          <span>
            Collection <em id="collection">{collection}</em>
          </span>
          <span>
            Heartbeat{" "}
            <em id="beat">{heartbeat === null ? "—" : ago(heartbeat)}</em>
          </span>
        </li>
        <li>
          <b>Signed ingress</b>
          <span>
            Waiting to send <em id="queued">{show(queued)}</em>
          </span>
          <span>
            Samples lost <em id="dropped">{show(dropped)}</em>
          </span>
        </li>
        <li>
          <b>Receiver and store</b>
          <span>
            Last accepted <em>{recent ? ago(recent[0]) : "—"}</em>
          </span>
        </li>
      </ol>
    </section>
  );
}

export function Live({ reading }: { reading: Reading }) {
  const { view, offline } = reading;
  const [focus, pick] = useState<Metric | null>(null);
  const [minutes, setMinutes] = useState(10);
  const [chosen, choose] = useState<number | null>(null);
  const { schedule, queries } = view;
  const points = view.points.filter((p) => p[0] < minutes * 60);
  const status = statusOf(reading);
  const latest = points.at(-1);
  const recent = latest && latest[0] < 45 ? latest : undefined;
  const quiet =
    recent && !offline && recent[5] === null ? (view.quiet ?? 0) : 0;
  const lastMean = [...view.points].reverse().find((p) => p[5] !== null);
  const past = chosen === null ? undefined : points[chosen];
  const shown = past ?? recent;
  const tone = recent ? toneOf(recent[6]) : "unknown";
  // A steady clock offset leaves the incident rules intact once a window is full.
  const waiting =
    view.clock === "unstable" ||
    (view.clock === "relative" && recent?.[6] === null);
  const finding =
    recent && !offline && waiting
      ? {
          title:
            view.clock === "relative"
              ? "Live rates are available"
              : "Waiting for stable samples",
          why:
            view.clock === "relative"
              ? "Incident analysis needs six steady minutes of samples."
              : "Rates and incident analysis are paused until sample timing is stable.",
          next: "",
        }
      : FINDINGS[tone];
  const empty = offline
    ? "Reconnecting…"
    : latest
      ? "No measurements available"
      : "Waiting for a sample";
  return (
    <div className="live monitor" data-tone={tone}>
      <div className="monitorbar">
        <div>
          <small>PostgreSQL 18　/　Synthetic workload</small>
          <h1>Database overview</h1>
        </div>
        <div className="tools">
          <span
            className="status"
            id="status"
            data-live={status.startsWith("Live")}
            aria-live="polite"
          >
            {status}
          </span>
          <div role="group" aria-label="Chart range">
            {[2, 5, 10].map((n) => (
              <button
                key={n}
                aria-pressed={minutes === n}
                onClick={() => {
                  choose(null);
                  setMinutes(n);
                }}
              >
                {n}m
              </button>
            ))}
          </div>
          <span className="cadence">
            <Icon name="clock" />
            15s
          </span>
        </div>
      </div>
      <div className="verdict">
        <Icon name="pulse" />
        <div>
          <h2 id="signal">
            {recent
              ? finding.title
              : latest
                ? "No current samples"
                : "Waiting for samples"}
          </h2>
          <p id="reason">{recent ? finding.why : empty}</p>
          {recent && finding.next && (
            <p>
              <b>Check next</b> · {finding.next}
            </p>
          )}
        </div>
        <a href="#incidents">View incidents →</a>
      </div>
      <div className="subbar">
        <span className="moment" data-past={Boolean(past)}>
          {past
            ? ago(past[0]) + " · " + FINDINGS[toneOf(past[6])].label
            : "Last " +
              minutes +
              " minutes · Hover or use arrow keys to compare"}
        </span>
        {focus && <button onClick={() => pick(null)}>Show all panels</button>}
      </div>
      <div className="graphgrid">
        {METRICS.filter((m) => !focus || focus === m).map((m) => {
          const value = measure(shown, m);
          const readings = points.flatMap((p) => measure(p, m) ?? []);
          return (
            <section className={"graph g-" + m.id} key={m.id}>
              <div className="graphhead">
                <h2>{m.name}</h2>
                <button
                  aria-label={(focus ? "Restore " : "Expand ") + m.name}
                  onClick={() => {
                    choose(null);
                    pick(focus ? null : m);
                  }}
                >
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 16 16"
                    aria-hidden="true"
                  >
                    <path
                      stroke="currentColor"
                      fill="none"
                      strokeWidth="1.5"
                      d={
                        focus
                          ? "M1 6h5V1m9 9h-5v5"
                          : "M1 6V1h5m9 9v5h-5M1 10v5h5m9-9V1h-5"
                      }
                    />
                  </svg>
                </button>
              </div>
              <div className="stat">
                <strong id={m.id}>
                  {show(
                    value,
                    value != null && value >= 100
                      ? 0
                      : m.id === "mean" && value != null && value < 0.1
                        ? 3
                        : m.digits,
                  )}
                </strong>{" "}
                {m.unit}
                <small>
                  {m.id === "mean" && quiet && !past ? (
                    lastMean ? (
                      <>
                        Last {show(lastMean[5], 3)} ms · {lastMean[0]}s ago
                      </>
                    ) : (
                      "No calls this interval"
                    )
                  ) : (
                    <>
                      Peak{" "}
                      {show(
                        readings.length ? Math.max(...readings) : null,
                        m.digits,
                      )}
                    </>
                  )}
                </small>
              </div>
              <Scope
                points={points}
                metric={m}
                chosen={past ? chosen : null}
                choose={choose}
                empty={
                  m.id === "mean" && quiet ? "No completed statements" : empty
                }
                minutes={minutes}
              />
            </section>
          );
        })}
      </div>
      <div className="signalkey">
        <b>Finding strip</b>
        {(["clear", "volume", "slower", "lock", "unknown"] as Tone[]).map(
          (t) => (
            <span key={t} data-tone={t}>
              <i />
              {FINDINGS[t].label}
            </span>
          ),
        )}
      </div>
      <details>
        <summary>Show the samples as a table</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Sample</th>
                {METRICS.map((m) => (
                  <th key={m.id}>
                    {m.name} {m.unit}
                  </th>
                ))}
                <th>Finding</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().map((p) => (
                <tr key={p[0]}>
                  <td>{ago(p[0])}</td>
                  {METRICS.map((m) => (
                    <td key={m.id}>{show(measure(p, m), m.digits)}</td>
                  ))}
                  <td>{FINDINGS[toneOf(p[6])].label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <div className="pair">
        <Ranking quiet={quiet} queries={offline || !recent ? [] : queries} />
        {schedule ? (
          <Cycle schedule={schedule} />
        ) : (
          !offline &&
          recent && <ActivityWindow points={points} minutes={minutes} />
        )}
      </div>
      <Path view={view} recent={recent} />
      <p id="note">
        {offline
          ? "Unable to reach the gateway. Retrying automatically."
          : "Updated every 15 seconds while this tab is visible. Gaps are missing or restricted readings."}
      </p>
    </div>
  );
}
