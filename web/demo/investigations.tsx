import { useState } from "react";
import { Icon } from "../chrome";

const replay = [
  [
    "Healthy",
    "Contact established",
    "The observer reads PostgreSQL every 15 seconds. The agent sends metrics and heartbeats over HTTPS.",
  ],
  [
    "Link down",
    "Waiting for contact",
    "The outbound path is blocked. The local agent continues sampling. The receiver cannot see the growing queue yet.",
  ],
  [
    "Signal lost",
    "Agent signal lost",
    "The last heartbeat is over 60 seconds old. Check the agent and its outbound path before concluding that PostgreSQL is down.",
  ],
  [
    "Reconnect",
    "First heartbeat received",
    "The agent sends the newest sample first. Backfilled samples restore history. Only a second timely heartbeat can close the alert.",
  ],
  [
    "Recovered",
    "Signal restored",
    "Two heartbeats arrived 15 seconds apart. The receiver has every sample once. The old heartbeat gap remains visible.",
  ],
] as const;
const snapshots = [0, 2, 5, 6, 7];

export function AgentReplay() {
  const [step, select] = useState(2);
  const slot = snapshots[step];
  const pending = step === 3 ? 2 : step === 4 ? 0 : slot;
  const open = step === 2 || step === 3;
  const [, title, note] = replay[step];
  return (
    <>
      <div className="line intro">
        <div>
          <h1>Did the database go down?</h1>
          <p>Simulated network outage · PostgreSQL · 15 s intervals</p>
        </div>
        <button onClick={() => select((step + 1) % replay.length)}>
          {step === 4 ? "Restart replay" : "Next event →"}
        </button>
      </div>
      <nav className="steps" aria-label="Replay events">
        {replay.map(([name], i) => (
          <button
            key={name}
            aria-pressed={i === step}
            onClick={() => select(i)}
          >
            <small>+{snapshots[i] * 15} s</small>
            {name}
          </button>
        ))}
      </nav>
      <div className="story">
        <section className="map">
          <div className="line">
            <h2>
              <Icon name="pulse" />
              Delivery timeline
            </h2>
            <small>+{slot * 15} s</small>
          </div>
          <div className="strips">
            {["Local sample", "Heartbeat", "Stored sample"].map((row, r) => (
              <div className="strip" key={row}>
                <span>{row}</span>
                {Array.from({ length: 8 }, (_, i) => {
                  const state =
                    i > slot
                      ? "Future"
                      : r === 1 && i > 0 && i < 6
                        ? "Missing"
                        : r === 2 && i > 0 && i <= pending
                          ? "Queued"
                          : "Present";
                  return (
                    <span
                      key={i}
                      data-status={state}
                      aria-label={row + " at " + i * 15 + " s: " + state}
                      role="img"
                    >
                      {state === "Present"
                        ? "✓"
                        : state === "Missing"
                          ? "×"
                          : state === "Queued"
                            ? "…"
                            : ""}
                    </span>
                  );
                })}
              </div>
            ))}
          </div>
          <p>
            ✓ Present &nbsp; × Missed &nbsp; … Queued &nbsp; · &nbsp; Blank
            slots are upcoming.
          </p>
          <div className="line stat">
            <span>Local SQLite queue</span>
            <b>{pending} pending</b>
          </div>
          <div className="line stat">
            <span>Receiver history</span>
            <b>
              {slot + 1 - pending} / {slot + 1} stored
            </b>
          </div>
        </section>
        <section className="narrative" aria-live="polite">
          <h2>
            <Icon name="scan" />
            Alert inbox
          </h2>
          <h3 className={open ? "warn" : "ok"}>{title}</h3>
          <p>{note}</p>
          <div className="line stat">
            Signal alert{" "}
            <b>{open ? "Open" : step === 4 ? "Resolved" : "Inactive"}</b>
          </div>
          <details>
            <summary>Why separate the signals?</summary>
            <p>
              Samples describe database activity. Heartbeats show recent agent
              contact and are never replayed. This simulation combines the local
              and receiver views for teaching.
            </p>
          </details>
        </section>
      </div>
    </>
  );
}

const workloads = [
  [
    "pgbench",
    "PostgreSQL 18.7",
    "Select only · 100,000 accounts",
    572035,
    "47,681.30",
    "0.042",
  ],
  [
    "Iris",
    "PostgreSQL 18.7",
    "pgbench · Aggregate 150 public flower measurements by species",
    280136,
    "23,350.17",
    "0.086",
  ],
  [
    "Sysbench",
    "MySQL 8.4.13",
    "Read only · 10,000 rows · Text protocol",
    30728,
    "2,559.57",
    "0.780",
  ],
] as const;
const number = (n: number) => n.toLocaleString("en-US");

export function Benchmarks() {
  const [index, select] = useState(0);
  const [name, engine, operation, count, rate, mean] = workloads[index];
  const mysql = index === 2;
  const completed = mysql ? count : workloads[0][3] + workloads[1][3];
  const observed = mysql ? 30728 : 852230;
  return (
    <>
      <div className="line intro">
        <div>
          <h1>What did the agent count?</h1>
          <p>Recorded lab run · 19 Dec 2026 UTC · 2 clients · 12 s per phase</p>
        </div>
        <nav aria-label="Workload">
          {workloads.map(([label], i) => (
            <button
              key={label}
              aria-pressed={i === index}
              onClick={() => select(i)}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>
      <div className="story">
        <section className="map">
          <h2>
            <Icon name="bars" />
            {engine} · {name}
          </h2>
          <strong className="big">
            {number(count)} <span>transactions</span>
          </strong>
          <p>{operation}</p>
          <div className="line stat">
            Throughput <b>{rate} tx/s</b>
          </div>
          <div className="line stat">
            Mean latency <b>{mean} ms</b>
          </div>
          <div className="line stat">
            Reported errors <b>0</b>
          </div>
        </section>
        <section className="narrative" aria-live="polite">
          <h2>
            <Icon name="scan" />
            Counter check
          </h2>
          <h3>
            {mysql ? "Exact match for this run" : "59 additional commits"}
          </h3>
          <div className="line stat">
            {mysql ? "Sysbench" : "pgbench + Iris"} <b>{number(completed)}</b>
          </div>
          <div className="line stat">
            Agent commits <b>{number(observed)}</b>
          </div>
          <p>
            {mysql
              ? "MySQL counts explicit COMMIT statements here. Changing the client protocol can hide completed work."
              : "The PostgreSQL counter covers both phases and other database activity. We cannot attribute the extra commits to either phase."}
          </p>
        </section>
      </div>
      <section>
        <h2>
          <Icon name="pulse" />
          Can a busy database show zero commits?
        </h2>
        <p>
          Separate two-second MySQL checks with Sysbench. The observer reads an
          explicit SQL counter.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Protocol</th>
                <th>Completed</th>
                <th>Counter delta</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Prepared</td>
                <td>6,932</td>
                <td className="warn">0</td>
              </tr>
              <tr>
                <td>Text</td>
                <td>5,541</td>
                <td className="ok">5,541</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>
          These short checks measure visibility. Different workloads and no
          warm-up make engine rankings unreliable.
        </p>
        <a href="https://github.com/jiminRolandSong/DIP/blob/main/docs/M21_BENCHMARKS.md">
          Method, Iris attribution and reproduction steps ↗
        </a>
      </section>
    </>
  );
}
