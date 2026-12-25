import { useState } from "react";
import { Icon } from "../chrome";

type State = "Receiving" | "Waiting for agent" | "Signal lost" | "Revoked";
type Database = { id: number; label: string; engine: string; state: State };
const START: Record<string, Database[]> = {
  Storefront: [
    {
      id: 1,
      label: "orders-primary",
      engine: "PostgreSQL",
      state: "Receiving",
    },
    { id: 2, label: "catalog", engine: "MySQL", state: "Signal lost" },
  ],
  Billing: [
    { id: 3, label: "ledger", engine: "PostgreSQL", state: "Receiving" },
  ],
};

/** A browser-only walkthrough of the private workspace. Nothing is stored. */
export function Workspace() {
  const [teams, update] = useState(START);
  const [team, select] = useState("Storefront");
  const [label, type] = useState("");
  const [engine, choose] = useState("PostgreSQL");
  const rows = teams[team];
  const name = label.trim();
  const taken = rows.some((row) => row.label === name);
  const change = (next: Database[]) => update({ ...teams, [team]: next });
  const move = (id: number, state: State) =>
    change(rows.map((row) => (row.id === id ? { ...row, state } : row)));
  function connect() {
    if (!name || taken || rows.length >= 6) return;
    const id =
      1 + Math.max(...Object.values(teams).flatMap((t) => t.map((r) => r.id)));
    change([...rows, { id, label: name, engine, state: "Waiting for agent" }]);
    type("");
  }
  const lost = rows.filter((row) => row.state === "Signal lost");
  return (
    <>
      <div className="line intro">
        <div>
          <h1>One place for every team’s databases</h1>
          <p>Try the private workspace. Changes stay in this tab.</p>
        </div>
        <nav aria-label="Signed in as">
          {Object.keys(teams).map((t) => (
            <button key={t} aria-pressed={t === team} onClick={() => select(t)}>
              {t}
            </button>
          ))}
        </nav>
      </div>
      <div className="story">
        <section className="fleet">
          <div className="line">
            <h2>
              <Icon name="db" />
              {team} databases
            </h2>
            <span>Other teams’ databases stay hidden</span>
          </div>
          <ul>
            {rows.map((row) => (
              <li key={row.id} data-state={row.state}>
                <div>
                  <b>{row.label}</b>
                  <span>{row.engine}</span>
                </div>
                <em>{row.state}</em>
                {row.state === "Revoked" ? (
                  <span>Access ended</span>
                ) : (
                  <div className="controls">
                    <button
                      aria-label={
                        (row.state === "Receiving"
                          ? "Cut the link to "
                          : "Start the agent for ") + row.label
                      }
                      onClick={() =>
                        move(
                          row.id,
                          row.state === "Receiving"
                            ? "Signal lost"
                            : "Receiving",
                        )
                      }
                    >
                      {row.state === "Receiving"
                        ? "Cut the link"
                        : "Start agent"}
                    </button>
                    <button
                      aria-label={"Revoke " + row.label}
                      onClick={() => move(row.id, "Revoked")}
                    >
                      Revoke
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <div className="connect">
            <label>
              Database label
              <input
                value={label}
                maxLength={40}
                placeholder="reporting-replica"
                onChange={(e) => type(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && connect()}
              />
            </label>
            <label>
              Engine
              <select value={engine} onChange={(e) => choose(e.target.value)}>
                <option>PostgreSQL</option>
                <option>MySQL</option>
              </select>
            </label>
            <button
              className="refresh"
              disabled={!name || taken || rows.length >= 6}
              onClick={connect}
            >
              Connect database
            </button>
          </div>
          <p role="status">
            {taken
              ? "This team already uses that label."
              : rows.length >= 6
                ? "This walkthrough holds six databases per team."
                : "The real workspace shows a one-time agent key here. It never asks for a database password."}
          </p>
        </section>
        <section className="inbox" aria-live="polite">
          <h2>
            <Icon name="pulse" />
            Alert inbox
          </h2>
          {lost.length ? (
            lost.map((row) => (
              <div className="alert" key={row.id}>
                <h3>Agent signal lost</h3>
                <p>
                  No heartbeat from {row.label}. Check the agent and its network
                  before concluding that the database is down.
                </p>
              </div>
            ))
          ) : (
            <p>No open alerts for {team}.</p>
          )}
          <a href="#agents">See how an outage recovers →</a>
        </section>
      </div>
    </>
  );
}
