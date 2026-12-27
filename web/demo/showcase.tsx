import { useState, type ReactNode } from "react";
import {
  FINDINGS,
  ago,
  show,
  toneOf,
  statusOf,
  type Reading,
  type Point,
  type View,
} from "./live";
import { Evidence } from "./now";

// One fictional checkout incident, sampled every 15 seconds. Never merge with the feed.
const rates = [
  312, 328, 316, 324, 320, 320, 52, 44, 40, 32, 285, 310, 325, 319, 330, 320,
];
const stamp = (i: number) =>
  new Date(Date.UTC(2026, 0, 1, 12, 0, i * 15)).toISOString().slice(11, 19);
const blocked = (i: number) => i >= 6 && i < 10;
const waiters = (i: number) => [1, 2, 3, 3][i - 6] ?? 0;
const mean = (start: number, end: number) =>
  rates.slice(start, end).reduce((a, b) => a + b, 0) / (end - start);
const base = mean(0, 6),
  during = mean(6, 10);
const difference = ((during / base - 1) * 100).toFixed(1);
const samplePoints: Point[] = rates.map((rate, i) => [
  (rates.length - i - 1) * 15,
  4 + waiters(i),
  waiters(i),
  rate,
  0,
  blocked(i) ? 32 : 8,
  blocked(i) ? ["lock"] : [],
]);

function Page({
  title,
  note,
  children,
}: {
  title: string;
  note: string;
  children: ReactNode;
}) {
  return (
    <div className="explore">
      <h1>{title}</h1>
      <p>{note}</p>
      {children}
    </div>
  );
}
function Numbers({ values }: { values: [string, string | number][] }) {
  return (
    <div className="readings">
      {values.map(([key, v]) => (
        <section key={key}>
          <span>{key}</span>
          <strong>{v}</strong>
        </section>
      ))}
    </div>
  );
}
function Options({
  labels,
  selected,
  change,
}: {
  labels: string[];
  selected: number;
  change: (n: number) => void;
}) {
  return (
    <div className="controls">
      {labels.map((label, i) => (
        <button
          key={label}
          aria-pressed={selected === i}
          onClick={() => change(i)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export function Queries({ reading }: { reading?: Reading }) {
  const [sort, setSort] = useState(0);
  const [choice, pick] = useState<number>();
  const demo: View["queries"] = [
    [1, 12, 384, 32, 3],
    [2, 32, 256, 8, 0],
    [3, 1, 80, 80, 0],
  ];
  const rows = reading
    ? !reading.offline && (reading.view.points.at(-1)?.[0] ?? 45) < 45
      ? (reading.view.queries ?? [])
      : []
    : demo;
  const field = ([2, 3, 1] as const)[sort];
  const sorted = [...rows].sort((a, b) => b[field] - a[field]);
  const selected = sorted.find((r) => r[0] === choice) ?? sorted[0];
  return (
    <Page
      title="Query performance"
      note={
        reading
          ? statusOf(reading) +
            " · Last minute · Up to six query groups. Numbers are local to this gateway."
          : "Synthetic checkout · Compare cost per call with total execution load."
      }
    >
      <section>
        <h2>Rank query groups</h2>
        <Options
          labels={["Execution load", "Mean time", "Calls / s"]}
          selected={sort}
          change={(n) => {
            setSort(n);
            pick(undefined);
          }}
        />
        {sorted.map((q) => (
          <button
            key={q[0]}
            className="barline"
            aria-pressed={q === selected}
            onClick={() => pick(q[0])}
          >
            <b>Query {q[0]}</b>
            <meter min={0} max={sorted[0][field] || 1} value={q[field]} />
            <span>
              {show(q[field], 2)} {["ms/s", "ms", "/s"][sort]}
            </span>
          </button>
        ))}
        {!selected && (
          <p>
            No current ranking. A complete minute of comparable statement
            statistics is required. Try the simulation above.
          </p>
        )}
      </section>
      {selected && (
        <>
          <h2>Query {selected[0]} · Evidence</h2>
          <Numbers
            values={[
              ["Calls / s", selected[1]],
              ["Execution ms/s", selected[2]],
              ["Mean time", selected[3] + " ms"],
              ["Sampled lock waits", selected[4]],
            ]}
          />
          <section>
            <h2>What to check</h2>
            <p>
              {selected[4]
                ? "Lock waits were sampled. Check the incident window before attributing the slowdown to a blocker."
                : "Compare call rate and execution time with the prior window. Brief waits can fall between samples."}
            </p>
            <a href={reading ? "#incidents" : "#locks"}>
              {reading
                ? "Inspect the live incident log"
                : "Inspect the simulated blockers"}{" "}
              →
            </a>
          </section>
        </>
      )}
    </Page>
  );
}

export function History({ reading }: { reading?: Reading }) {
  const [filter, set] = useState(0);
  const points = reading ? reading.view.points : samplePoints;
  const filtered = points
    .map((p, i) => ({ p, i }))
    .filter(
      ({ p }) =>
        !filter ||
        (filter === 1 ? (p[2] ?? 0) > 0 : p.slice(1, 7).includes(null)),
    );
  return (
    <Page
      title="Sample history"
      note={
        reading
          ? statusOf(reading) + " · Last 10 minutes · Ages at refresh"
          : "Synthetic checkout · 15-second samples · UTC"
      }
    >
      <section>
        <Options
          labels={["All samples", "Lock waits", "Incomplete"]}
          selected={filter}
          change={set}
        />
        <p>
          {filtered.length} of {points.length} readings · A dash means the
          measurement is unavailable.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {["Time", "TPS", "Mean ms", "Active", "Waiting", "Finding"].map(
                  (h) => (
                    <th key={h}>{h}</th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {filtered.reverse().map(({ p, i }) => (
                <tr key={i}>
                  <td>{reading ? ago(p[0]) : stamp(i)}</td>
                  <td>
                    {p[3] == null || p[4] == null ? "—" : show(p[3] + p[4], 1)}
                  </td>
                  <td>{show(p[5], 1)}</td>
                  <td>{show(p[1])}</td>
                  <td>{show(p[2])}</td>
                  <td>{FINDINGS[toneOf(p[6])].label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!filtered.length && <p>No matching samples.</p>}
      </section>
    </Page>
  );
}

export function Recorded({ reading }: { reading: Reading }) {
  const [chosen, select] = useState<number>();
  const { view, at } = reading;
  const rows = (view.details ?? []).flatMap((detail, i) =>
    view.incidents?.[i] && detail[1].length === 24
      ? [
          {
            detail,
            event: view.incidents[i],
            time: at - view.incidents[i][0] * 1000,
          },
        ]
      : [],
  );
  const current =
    rows.find(
      (r) => chosen !== undefined && Math.abs(chosen - r.time) < 20000,
    ) ?? rows[0];
  return (
    <Page
      title="Incident replay"
      note={
        statusOf(reading) +
        " · Recorded synthetic windows · Each chart compares five minutes with the next minute."
      }
    >
      {current ? (
        <>
          <section>
            <div className="controls">
              {rows.map(({ time, event }) => (
                <button
                  key={time}
                  aria-pressed={time === current.time}
                  onClick={() => select(time)}
                >
                  Query {event[3]} · {ago(event[0])}
                </button>
              ))}
            </div>
            <h2>{FINDINGS[current.event[2]].title}</h2>
            <p>{FINDINGS[current.event[2]].why}</p>
          </section>
          <Evidence
            key={Math.round((at / 1000 - current.detail[0]) / 15)}
            incident={current.event}
            detail={current.detail}
            at={at}
          />
        </>
      ) : (
        <section>No retained incident window is available.</section>
      )}
      <a href="#replay/example">
        Explore a simulated incident with blocker details →
      </a>
    </Page>
  );
}

function Blockers({ index }: { index: number }) {
  const n = waiters(index);
  return (
    <section>
      <h2>Direct blocking relationships</h2>
      {n ? (
        <>
          <div className="edges">
            <b>
              S1 · Idle in transaction
              <br />
              {75 + (index - 6) * 15} s open
            </b>
            <span>blocks</span>
            <div>
              {Array.from({ length: n }, (_, j) => (
                <strong key={j}>
                  S{j + 2} · Waiting {(index - 6 - j) * 15 + 3} s
                </strong>
              ))}
            </div>
          </div>
          <p>
            Check whether the client holding the transaction is waiting for
            input. A sampled wait alone cannot prove the cause of a throughput
            drop.
          </p>
        </>
      ) : (
        <p>No lock waiters in this snapshot.</p>
      )}
      <p>Session numbers apply to this snapshot only.</p>
    </section>
  );
}

export function Checkout({
  mode,
}: {
  mode: "health" | "sessions" | "locks" | "replay";
}) {
  const [index, go] = useState(8);
  const [limited, limit] = useState(false);
  const n = waiters(index),
    active = 4 + n,
    idleTx = Number(blocked(index)),
    idle = 8,
    total = active + idle + idleTx;
  const phase = index < 6 ? 0 : index < 10 ? 1 : 2;
  const title = {
    health: "Database health",
    sessions: "Sessions",
    locks: "Locks & blocking",
    replay: "Incident replay",
  }[mode];
  const sessions = mode === "sessions" || mode === "locks";
  return (
    <Page
      title={title}
      note="Checkout simulation · PostgreSQL 18 · 1 Jan 2026 · UTC"
    >
      <section>
        <div className="line">
          <h2>Throughput · {rates[index]} TPS</h2>
          <Options
            labels={["Before", "During", "After"]}
            selected={phase}
            change={(v) => go([4, 8, 13][v])}
          />
        </div>
        <div className="sparkbars">
          {rates.map((v, i) => (
            <button
              key={i}
              aria-label={stamp(i) + " · " + v + " TPS"}
              aria-pressed={i === index}
              data-blocked={blocked(i)}
              onClick={() => go(i)}
            >
              <svg
                viewBox="0 0 24 100"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <rect y={100 - v / 3.5} width="24" height={v / 3.5} />
              </svg>
            </button>
          ))}
        </div>
        <div className="line">
          <span>{stamp(0)}</span>
          <b>{stamp(index)} UTC</b>
          <span>{stamp(15)}</span>
        </div>
        <input
          type="range"
          aria-label="Replay sample"
          min="0"
          max="15"
          value={index}
          onChange={(e) => go(Number(e.target.value))}
        />
        <p>
          Each bar shows 15 seconds. Pink marks samples with observed lock
          waits.
        </p>
      </section>
      {mode === "health" && (
        <>
          <Numbers
            values={[
              ["Connections", total + 1 + " / 100"],
              ["Cache hit", blocked(index) ? "96.8%" : "99.4%"],
              ["Database size", "2.4 GB"],
              ["Deadlocks", "0"],
            ]}
          />
          <section>
            <h2>Connection capacity</h2>
            <meter min={0} max={100} value={total + 1} />
            <p>
              {99 - total} connection slots remain before reserves. The count
              includes one observer.{" "}
              {n
                ? "Waits are present despite spare capacity."
                : "No waiters at the selected time."}
            </p>
            <a href="#sessions">Inspect visible clients →</a>
          </section>
        </>
      )}
      {sessions && (
        <>
          <section>
            <Options
              labels={["Database-wide", "Restricted observer"]}
              selected={Number(limited)}
              change={(v) => limit(Boolean(v))}
            />
          </section>
          {limited ? (
            <section>
              <h2>Session details unavailable</h2>
              <p>
                Other clients are hidden. Missing visibility cannot establish
                zero waits. The throughput chart above is the full demo
                reference.
              </p>
            </section>
          ) : (
            <>
              <Numbers
                values={[
                  ["Running", active],
                  ["Idle", idle],
                  ["Idle in transaction", idleTx],
                  ["Lock waiters", n],
                ]}
              />
              {mode === "sessions" ? (
                <section>
                  <h2>Long-running work · 60 s threshold</h2>
                  <p>
                    {idleTx
                      ? "One transaction has remained open for " +
                        (75 + (index - 6) * 15) +
                        " seconds while idle."
                      : "No long transactions observed."}{" "}
                    No active statements exceed the threshold. Running includes
                    lock waiters.
                  </p>
                  <a href="#locks">Follow the blocking chain →</a>
                </section>
              ) : (
                <>
                  <Blockers index={index} />
                  <a href="#replay/example">Compare before and after →</a>
                </>
              )}
            </>
          )}
        </>
      )}
      {mode === "replay" && (
        <>
          <Numbers
            values={[
              ["Before · TPS", base],
              ["During · TPS", during],
              ["Change", difference + "%"],
              ["After · TPS", show(mean(10, 16), 1)],
            ]}
          />
          <section>
            <h2>
              {index < 6
                ? "Baseline"
                : index < 8
                  ? "Waiting for confirmation"
                  : index < 11
                    ? "Sustained lock waits"
                    : "Recovered"}
            </h2>
            <p>
              The third blocked sample opens the incident at 12:02:00. Two clear
              samples confirm recovery at 12:02:45.
            </p>
            <a href="#advisor">Review the evidence →</a>
          </section>
          <Blockers index={index} />
        </>
      )}
    </Page>
  );
}

export function Advisor() {
  const [agreed, consent] = useState(false);
  const [done, review] = useState(false);
  return (
    <Page
      title="AI Advisor"
      note="Simulation only · Fixed example response · No API request or charge"
    >
      <section>
        <h2>What changed during checkout?</h2>
        <p>
          Throughput fell from {base} to {during} TPS. A slower downstream
          service could also reduce demand.
        </p>
        <a href="#replay/example">Inspect the simulated timeline →</a>
      </section>
      <section>
        <h2>Preview the evidence</h2>
        <ol>
          <li>Mean transaction rate changed by {difference}%.</li>
          <li>Peak lock waiters in four database-wide incident samples · 3.</li>
        </ol>
        <p>
          The provider would select one observation and one next check. Only
          aggregate evidence and fixed instructions are eligible. The private
          Workspace requires owner consent for each request.
        </p>
        {!done ? (
          <>
            <label>
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => consent(e.target.checked)}
              />{" "}
              Simulate one-time consent
            </label>
            <button
              disabled={!agreed}
              onClick={() => {
                review(true);
                consent(false);
              }}
            >
              Run simulated review
            </button>
          </>
        ) : (
          <div role="status">
            <h2>Selected evidence · Lock waits</h2>
            <p>
              Check the idle transaction and direct blockers. Timing alone
              cannot prove causality.
            </p>
            <button onClick={() => review(false)}>Reset example</button>
          </div>
        )}
      </section>
    </Page>
  );
}

const week = [0, 2, 0, 4, 1, 0, 0];
export function Weekly() {
  const [day, select] = useState(3);
  const expected = 40317,
    missing = week.reduce((a, b) => a + b);
  return (
    <Page
      title="Weekly reports"
      note="Simulated checkout · Seven rolling UTC intervals · Three pending slots excluded"
    >
      <Numbers
        values={[
          ["Observed", (expected - missing).toLocaleString("en-US")],
          ["Coverage", ((1 - missing / expected) * 100).toFixed(2) + "%"],
          ["Missing", missing],
          ["Recovered incidents", 1],
        ]}
      />
      <section>
        <h2>Daily evidence</h2>
        <p>Choose a day. Bar length shows the number of missing slots.</p>
        {week.map((count, i) => (
          <button
            key={i}
            className="barline"
            aria-pressed={i === day}
            onClick={() => select(i)}
          >
            <b>Day {i + 1}</b>
            <meter min={0} max={4} value={count} />
            <span>{count} missing</span>
          </button>
        ))}
      </section>
      <section>
        <h2>
          Day {day + 1} · {day === 3 ? "Lock contention" : "No incident opened"}
        </h2>
        <p>
          {(day === 6 ? 5757 : 5760) - week[day]} observations · {week[day]}{" "}
          missing. Coverage measures collection. Database uptime requires
          separate evidence.
        </p>
        {day === 3 && <a href="#replay/example">Replay checkout incident →</a>}
      </section>
    </Page>
  );
}

export function Notices() {
  const [ack, setAck] = useState(false),
    [muted, mute] = useState(false),
    [filter, set] = useState(0);
  return (
    <Page
      title="Notification center"
      note="Simulation · Changes reset when you leave this page. No notifications are sent."
    >
      <section>
        <div className="line">
          <Options
            labels={["All", "Open", "Acknowledged", "Recovered"]}
            selected={filter}
            change={set}
          />
          <button aria-pressed={muted} onClick={() => mute(!muted)}>
            {muted ? "Resume notices" : "Mute notices"}
          </button>
        </div>
        <p>
          {muted ? "Muted · Detection continues" : "In-app notices enabled"}
        </p>
      </section>
      {(!filter || filter === (ack ? 2 : 1)) && (
        <section>
          <small>{ack ? "Acknowledged" : "Open"}</small>
          <h2>Agent signal lost · catalog</h2>
          <p>
            Heartbeat overdue. Verify connectivity before assuming a database
            outage.
          </p>
          {!ack && <button onClick={() => setAck(true)}>Acknowledge</button>}{" "}
          <a href="#agents">Walk through recovery →</a>
        </section>
      )}
      {(!filter || filter === 3) && (
        <section>
          <small>Recovered</small>
          <h2>Sustained lock waits · checkout</h2>
          <a href="#replay/example">Inspect the incident →</a>
        </section>
      )}
      {filter === (ack ? 1 : 2) && <p>No matching incidents.</p>}
    </Page>
  );
}

export function Delivery() {
  const [step, set] = useState(0);
  const queued = [0, 5, 2, 0][step];
  return (
    <Page
      title="Agents"
      note="Simulation · Follow eight samples through a delivery interruption"
    >
      <section>
        <Options
          labels={["Online", "Disconnected", "Draining", "Restored"]}
          selected={step}
          change={set}
        />
      </section>
      <Numbers
        values={[
          ["Stored", 8 - queued],
          ["Queued", queued],
          ["Dropped", 0],
          ["Storage error", "No"],
        ]}
      />
      <section>
        <h2>Agent → Ingress → Store</h2>
        <meter min={0} max={8} value={8 - queued} />
        <p>
          {
            [
              "All samples reached the store.",
              "The agent keeps observations in its local queue while the receiver is unreachable.",
              "Delivery resumed. Two samples still await confirmation.",
              "The queue is empty. All eight observations reached storage.",
            ][step]
          }
        </p>
        <a href="#agents">Follow an outage step by step →</a>
      </section>
    </Page>
  );
}

export function Diagnostics({ reading }: { reading: Reading }) {
  const { agent, heartbeat, points } = reading.view;
  const last = points.at(-1);
  const fresh = heartbeat !== null && heartbeat < 45 && !reading.offline;
  const [stage, setStage] = useState(0);
  const checks = [
    !fresh || !agent
      ? "Await a fresh heartbeat before evaluating collection."
      : agent[0] === "available"
        ? "The observer reported a successful poll."
        : "Collection is unavailable. Check observer connectivity and permissions.",
    !fresh || !agent
      ? "Queue state is unknown."
      : agent[3]
        ? "Storage error reported. Inspect local queue storage."
        : agent[2]
          ? "Dropped samples reported. Check local capacity and delivery history."
          : agent[1]
            ? "Samples are waiting. Compare the backlog after the next heartbeat."
            : "No pending samples or storage error reported.",
    last && last[0] < 45
      ? "A recent sample reached the gateway. Check history for earlier gaps."
      : "No recent sample. Check agent contact and the delivery path.",
  ];
  return (
    <Page
      title="Agents"
      note={statusOf(reading) + " · PostgreSQL 18 · Last reported values"}
    >
      <Numbers
        values={[
          ["Heartbeat", heartbeat === null ? "—" : ago(heartbeat)],
          ["Pending", show(agent?.[1])],
          ["Dropped", show(agent?.[2])],
          ["Storage error", !agent ? "—" : agent[3] ? "Yes" : "No"],
        ]}
      />
      <section>
        <h2>Collection checks</h2>
        <Options
          labels={["Observer", "Local queue", "Delivery"]}
          selected={stage}
          change={setStage}
        />
        <p role="status">{checks[stage]}</p>
        <a href="#workspace">Check contact losses →</a>
      </section>
      <section>
        <h2>Latest sample</h2>
        <p>{last ? ago(last[0]) : "Waiting for data"}</p>
        <a href="#history">Inspect samples →</a>
      </section>
    </Page>
  );
}
