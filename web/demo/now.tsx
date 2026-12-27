// Live versions of the example pages. Every number comes from the same feed.
import { useState } from "react";
import { Icon } from "../chrome";
import type { S } from "../data";
import { outlook } from "../outlook";
import { Trends } from "../trend";
import {
  FINDINGS,
  ago,
  show,
  statusOf,
  type Incident,
  type Point,
  type Reading,
} from "./live";

const SLOTS = 40; // Ten minutes of 15-second slots.

const span = (seconds: number) =>
  seconds < 60
    ? seconds + " s"
    : seconds < 5400
      ? Math.round(seconds / 60) + " min"
      : (seconds / 3600).toFixed(1) + " h";

const clock = (at: number, age: number) =>
  new Date(at - age * 1000).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });

function Status({ reading }: { reading: Reading }) {
  const status = statusOf(reading);
  return (
    <p
      className="status"
      id="status"
      data-live={status === "Live"}
      data-tone="clear"
      aria-live="polite"
    >
      {status}
    </p>
  );
}

/** Two bars on one scale. The words carry the numbers. */
function Change({
  name,
  unit,
  before,
  during,
}: {
  name: string;
  unit: string;
  before: number;
  during: number;
}) {
  const max = Math.max(before, during) || 1;
  const digits = during >= 100 ? 0 : 1;
  return (
    <div className="change">
      <div className="line">
        <b>{name}</b>
        <strong>{before ? "×" + (during / before).toFixed(1) : "—"}</strong>
      </div>
      {(
        [
          ["Before", before],
          ["During", during],
        ] as const
      ).map(([label, value]) => (
        <div className="row" key={label}>
          <span>{label}</span>
          <svg
            viewBox="0 0 100 8"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <rect className="track" width="100" height="8" />
            <rect
              className={label === "During" ? "hot" : ""}
              width={(100 * value) / max}
              height="8"
            />
          </svg>
          <span>
            {show(value, digits)} {unit}
          </span>
        </div>
      ))}
    </div>
  );
}

const precise = (at: number) => new Date(at).toLocaleTimeString("en-GB"); // 24 hours, with seconds.

/** The measured six minutes behind one incident, like the worked example. */
export function Evidence({
  incident,
  detail: [age, intervals],
  at,
}: {
  incident: Incident;
  detail: NonNullable<Reading["view"]["details"]>[number];
  at: number;
}) {
  const [, , , query, rate0, rate1, mean0, mean1, waits] = incident;
  // Ages are whole seconds. Windows end on a 15-second slot.
  const end = Math.round((at / 1000 - age) / 15) * 15000;
  const start = end - 360000;
  const locks = intervals.map((i) => i[2]);
  const before = locks.slice(0, 20).filter(Boolean).length;
  const brief = (v: number) =>
    v < 100 ? Number(v.toPrecision(3)) : Math.round(v);
  return (
    <>
      <div className="story">
        <Trends
          start={start}
          time={precise}
          zone=""
          metrics={[
            {
              name: "Execution time",
              unit: "ms/s",
              icon: "pulse",
              values: intervals.map((i) => i[1]),
              base: brief(rate0 * mean0),
              value: brief(rate1 * mean1),
            },
            {
              name: "Mean latency",
              unit: "ms",
              icon: "clock",
              values: intervals.map(([calls, ms]) =>
                calls ? ms / calls : null,
              ),
              base: brief(mean0),
              value: brief(mean1),
            },
            {
              name: "Call rate",
              unit: "calls/s",
              icon: "bars",
              values: intervals.map((i) => i[0]),
              base: brief(rate0),
              value: brief(rate1),
            },
            {
              name: "Lock samples",
              unit: "",
              icon: "lock",
              values: locks,
              base: 0,
              value: waits ?? 0,
            },
          ]}
        />
        <section className="comparison">
          <div className="line">
            <h2>Window comparison</h2>
            <span>Query {query}</span>
          </div>
          <table>
            <thead>
              <tr>
                <th>Metric</th>
                <th>Before</th>
                <th>During</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  ["Calls/s", brief(rate0), brief(rate1)],
                  ["Mean ms", brief(mean0), brief(mean1)],
                  [
                    "Execution ms/s",
                    brief(rate0 * mean0),
                    brief(rate1 * mean1),
                  ],
                  [
                    "Readings with waits",
                    `${before} of 20`,
                    `${show(waits)} of 4`,
                  ],
                ] as const
              ).map(([name, a, b]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <details>
            <summary>Inspect {intervals.length} intervals</summary>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Calls/s</th>
                    <th>Exec ms/s</th>
                    <th>Waits</th>
                  </tr>
                </thead>
                <tbody>
                  {intervals.map(([calls, ms, lock], i) => (
                    <tr key={i}>
                      <td>{precise(start + (i + 1) * 15000)}</td>
                      <td>{brief(calls)}</td>
                      <td>{brief(ms)}</td>
                      <td>{show(lock)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      </div>
    </>
  );
}

export function LiveIncidents({ reading }: { reading: Reading }) {
  const { view, offline, at } = reading;
  const [chosen, choose] = useState<number | null>(null);
  const log = view.incidents ?? [];
  // An age grows with every reading. The start time identifies an entry.
  const start = (i: Incident) => at - i[0] * 1000;
  const found = log.find(
    (i) => chosen !== null && Math.abs(start(i) - chosen) < 20000,
  );
  const open = found ?? log[0];
  const detail = open && view.details?.[log.indexOf(open)];
  const active = (i: Incident) => i[1] < 45;
  const title =
    offline || !view.points.length
      ? "Waiting for the log"
      : !view.incidents
        ? "The log is not available yet"
        : !log.length
          ? "No incidents so far"
          : active(log[0])
            ? FINDINGS[log[0][2]].title
            : log.length === 1
              ? "One incident, now over"
              : log.length + " incidents, all over";
  return (
    <div className="now" data-tone={open?.[2] ?? "clear"}>
      <Status reading={reading} />
      <div className="intro">
        <h1>{title}</h1>
        <p>
          {view.since != null &&
            `Recorded since ${clock(at, view.since)}, up to one day. `}
          The rules compare each minute with the previous five.
        </p>
      </div>
      {open && (
        <div className="story">
          <section className="log">
            <h2>Incident log</h2>
            <ol>
              {log.map((entry) => {
                const [from, to, code, query, , , before, during] = entry;
                return (
                  <li key={start(entry)} data-tone={code}>
                    <button
                      aria-pressed={entry === open}
                      onClick={() => choose(start(entry))}
                    >
                      <time>{clock(at, from)}</time>
                      <span>
                        <b>{FINDINGS[code].title}</b>
                        Query {query} ·{" "}
                        {code === "volume"
                          ? `${show(entry[4], 1)} → ${show(entry[5], 1)} calls/s`
                          : `${show(before, 1)} → ${show(during, during < 100 ? 1 : 0)} ms`}
                      </span>
                      <em>
                        {active(entry) ? "Now" : span(Math.max(15, from - to))}
                      </em>
                    </button>
                  </li>
                );
              })}
            </ol>
          </section>
          <section className="detail" aria-live="polite">
            <div className="line">
              <h2>{FINDINGS[open[2]].title}</h2>
              <span>
                {clock(at, open[0])}–{active(open) ? "now" : clock(at, open[1])}
              </span>
            </div>
            <p>{FINDINGS[open[2]].why}</p>
            <Change
              name="Time per call"
              unit="ms"
              before={open[6]}
              during={open[7]}
            />
            <Change
              name="Call rate"
              unit="/s"
              before={open[4]}
              during={open[5]}
            />
            <div className="line stat">
              Readings with lock waits<b>{show(open[8])} of 4</b>
            </div>
            <div className="coach">
              <h4>
                <Icon name="spark" /> What to check
              </h4>
              <p>{FINDINGS[open[2]].next}</p>
            </div>
          </section>
        </div>
      )}
      {open && detail?.[1].length === 24 && (
        <Evidence
          key={Math.round(start(open) / 15000)}
          incident={open}
          detail={detail}
          at={at}
        />
      )}
      <p id="note">
        {open && view.details && detail?.[1].length !== 24
          ? "The intervals are kept for the newest incidents only. "
          : ""}
        Before is the previous five minutes. During is the strongest minute. The
        end is the last detection, which can follow the disturbance by a minute.{" "}
        <a href="#incidents/example">Study a worked example →</a>
      </p>
    </div>
  );
}

const SIGNALS = [
  { name: "Transactions", unit: "/s", field: 3, key: "commits_per_s" },
  // The outlook allows one unit of change here, which suits milliseconds too.
  { name: "Mean statement", unit: "ms", field: 5, key: "active_count" },
] as const;

/** Slot of each point, counted back from the newest one. */
function slots(points: Point[]) {
  const last = points.at(-1)?.[0] ?? 0;
  const map = new Map<number, Point>();
  for (const p of points) map.set(Math.round((p[0] - last) / 15), p);
  return map;
}

function project(points: Point[], signal: (typeof SIGNALS)[number]) {
  const by = slots(points);
  const rows = Array.from({ length: SLOTS }, (_, i) => {
    const value = by.get(SLOTS - 1 - i)?.[signal.field] ?? null;
    return {
      slot_utc: new Date(i * 15000).toISOString(),
      quality: {},
      [signal.key]: value,
    } as unknown as S["Metric"];
  });
  // Every slot is judged only by the twenty before it.
  return rows.map((row, i) => ({
    value: row[signal.key] ?? null,
    fit: outlook(rows.slice(0, i + 1), i * 15000, signal.key),
  }));
}

export function LiveForecast({ reading }: { reading: Reading }) {
  const { view } = reading;
  const [signal, pick] = useState<(typeof SIGNALS)[number]>(SIGNALS[0]);
  const all = project(view.points, signal);
  const latest = view.points.at(-1);
  const fresh = latest !== undefined && latest[0] < 45;
  const now = fresh ? all.at(-1)! : { value: null, fit: null };
  const unusual = all.filter((p) => p.fit?.anomaly).length;
  const peak = Math.max(
    1,
    ...all.map((p) =>
      Math.max(p.value ?? 0, p.fit ? p.fit.expected + p.fit.tolerance : 0),
    ),
  );
  const x = (i: number) => (1000 * i) / SLOTS;
  const y = (v: number) => 292 - (280 * Math.max(0, v)) / peak;
  // Consecutive slots with a value, or with a fit, form one shape.
  const runs = (has: (p: (typeof all)[number]) => boolean) => {
    const result: number[][] = [];
    all.forEach((p, i) => {
      if (!has(p)) return;
      if (result.at(-1)?.at(-1) === i - 1) result.at(-1)!.push(i);
      else result.push([i]);
    });
    return result;
  };
  const join = (run: number[], value: (i: number) => number) =>
    run.map((i) => `${x(i)} ${y(value(i))}`).join("L");
  return (
    <div className="now" data-tone={now.fit?.anomaly ? "slower" : "clear"}>
      <Status reading={reading} />
      <div className="line intro">
        <div>
          <h1>
            {!now.fit
              ? "Forecast withheld"
              : now.fit.anomaly
                ? "This value is unusual"
                : "Within the trend"}
          </h1>
          <p>
            {now.fit
              ? "The trend uses the 20 samples before this one."
              : "A forecast needs 21 samples in a row and a current reading."}
          </p>
        </div>
        <nav aria-label="Signal">
          {SIGNALS.map((s) => (
            <button
              key={s.name}
              aria-pressed={s === signal}
              onClick={() => pick(s)}
            >
              {s.name}
            </button>
          ))}
        </nav>
      </div>
      <div className="story">
        <section className="forecast">
          <div className="line">
            <h2>{signal.name}</h2>
            <span>Last 10 minutes</span>
          </div>
          <div className="scope">
            <div className="levels" aria-hidden="true">
              <span>{show(peak, peak < 10 ? 1 : 0)}</span>
              <span>0</span>
            </div>
            <div className="screen">
              <svg
                viewBox="0 0 1000 300"
                preserveAspectRatio="none"
                role="img"
                aria-label={`${signal.name} with the expected range. ${unusual} unusual ${unusual === 1 ? "value" : "values"}.`}
              >
                {[12, 152, 292].map((at) => (
                  <path key={at} className="rule" d={`M0 ${at}H1000`} />
                ))}
                {runs((p) => p.fit !== null).map((run) => (
                  <g key={run[0]}>
                    <path
                      className="band"
                      d={`M${join(run, (i) => all[i].fit!.expected + all[i].fit!.tolerance)}L${join([...run].reverse(), (i) => all[i].fit!.expected - all[i].fit!.tolerance)}Z`}
                    />
                    <path
                      className="expected"
                      d={"M" + join(run, (i) => all[i].fit!.expected)}
                    />
                  </g>
                ))}
                {now.fit && (
                  <path
                    className="expected ahead"
                    d={`M${x(SLOTS - 1)} ${y(now.fit.expected)}L${x(SLOTS)} ${y(now.fit.next)}`}
                  />
                )}
                {runs((p) => p.value !== null).map((run) => (
                  <path
                    key={run[0]}
                    className="trace"
                    data-tone="clear"
                    d={"M" + join(run, (i) => all[i].value!)}
                  />
                ))}
              </svg>
              {all.map(
                (p, i) =>
                  p.fit?.anomaly && (
                    <i
                      key={i}
                      className="dot"
                      data-tone="slower"
                      style={{
                        left: x(i) / 10 + "%",
                        top: y(p.value!) / 3 + "%",
                      }}
                    />
                  ),
              )}
              {now.fit && (
                <i
                  className="dot next"
                  style={{ left: "100%", top: y(now.fit.next) / 3 + "%" }}
                />
              )}
            </div>
            <div className="ticks" aria-hidden="true">
              <span>10 min ago</span>
              <span>5 min ago</span>
              <span>Next</span>
            </div>
            <p className="key">
              <span data-tone="clear">
                <i /> Measured
              </span>
              <span data-tone="volume">
                <i /> Expected range
              </span>
              <span data-tone="slower">
                <i /> Unusual value
              </span>
              <span className="ahead">
                <i /> Next estimate
              </span>
            </p>
          </div>
        </section>
        <section className="narrative">
          <h2>
            <Icon name="spark" /> This sample
          </h2>
          <strong className="big">
            {show(now.value, 1)} <span>{signal.unit}</span>
          </strong>
          <div className="line stat">
            Expected<b>{show(now.fit?.expected, 1)}</b>
          </div>
          <div className="line stat">
            Allowed difference
            <b>{now.fit ? "± " + show(now.fit.tolerance, 1) : "—"}</b>
          </div>
          <div className="line stat">
            Next 15 seconds<b>{show(now.fit?.next, 1)}</b>
          </div>
          <div className="line stat">
            Unusual in 10 minutes<b>{unusual}</b>
          </div>
          <p>
            Theil–Sen trend with a heuristic limit. The planned surges appear
            here because the trend cannot foresee them. An unusual value does
            not name a cause.
          </p>
        </section>
      </div>
      <p id="note">
        The forecast runs in your browser on the live samples.{" "}
        <a href="#forecast/example">Try the fixed example →</a>
      </p>
    </div>
  );
}

export function LiveAgent({ reading }: { reading: Reading }) {
  const { view, offline, at } = reading;
  const { heartbeat, agent, since, points, outages } = view;
  const lost = heartbeat === null || heartbeat >= 60;
  // Slots are counted back from now, so a silent agent shows as missing.
  const seen = new Set(points.map((p) => Math.floor(p[0] / 15)));
  const strip = Array.from({ length: SLOTS }, (_, i) => {
    const slot = SLOTS - 1 - i;
    if (seen.has(slot)) return "Present";
    if (since == null || slot * 15 >= since) return "Future";
    // A sample can arrive just before or after its slot turns.
    if (slot === 0 || (seen.has(slot - 1) && seen.has(slot + 1)))
      return slot === 0 ? "Future" : "Present";
    return "Missing";
  });
  const missing = strip.filter((s) => s === "Missing").length;
  return (
    <div className="now" data-tone={lost ? "lock" : "clear"}>
      <Status reading={reading} />
      <div className="intro">
        <h1>
          {offline || !reading.reads
            ? "Waiting for the gateway"
            : lost
              ? "Agent signal lost"
              : "The agent is reporting"}
        </h1>
        <p>
          {lost
            ? "No heartbeat for a minute. Check the agent and its network path before blaming the database."
            : "A heartbeat and a sample arrive every 15 seconds."}
        </p>
      </div>
      <section className="board">
        <div className="metrics facts">
          {[
            ["Last heartbeat", heartbeat === null ? "—" : ago(heartbeat)],
            ["Waiting to send", show(agent?.[1])],
            ["Samples lost", show(agent?.[2])],
            ["Watching for", since == null ? "—" : span(since)],
          ].map(([name, value]) => (
            <div key={name}>
              <span>{name}</span>
              <strong>
                <b>{value}</b>
              </strong>
            </div>
          ))}
        </div>
        <h2>Samples in the last 10 minutes</h2>
        <div
          className="delivery"
          role="img"
          aria-label={
            missing ? missing + " samples missing" : "No samples missing"
          }
        >
          {strip.map((state, i) => (
            <i key={i} data-state={state} />
          ))}
        </div>
        <div className="ticks" aria-hidden="true">
          <span>10 min ago</span>
          <span>{missing ? missing + " missing" : "None missing"}</span>
          <span>Now</span>
        </div>
      </section>
      <section className="log">
        <h2>Contact losses</h2>
        {outages?.length ? (
          <ol>
            {outages.map(([from, to, recovered, expected]) => (
              <li key={from - to + "-" + expected} data-tone="lock">
                <div>
                  <time>{clock(at, from)}</time>
                  <span>
                    <b>Silent for {span(from - to)}</b>
                    {recovered} of {expected} samples recovered from the local
                    queue
                  </span>
                  <em>{recovered >= expected ? "Complete" : "Gap remains"}</em>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p>
            {since == null || !outages
              ? "The log is not available yet."
              : `No silence longer than a minute since ${clock(at, since)}.`}
          </p>
        )}
      </section>
      <p id="note">
        The agent keeps up to an hour of samples on disk and sends them after a
        network failure. The log starts over when the gateway restarts.{" "}
        <a href="#agents">Replay a simulated outage →</a>
      </p>
    </div>
  );
}
