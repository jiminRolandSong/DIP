import { useEffect, useState } from "react";
import { Icon } from "../chrome";

// The same grants as deploy/target/target.sql and lab/mysql-init.sh.
const ENGINES = {
  PostgreSQL: {
    flag: "postgresql",
    sql: `CREATE ROLE dip_observer LOGIN CONNECTION LIMIT 3;
ALTER ROLE dip_observer
  SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE your_database TO dip_observer;
GRANT USAGE ON SCHEMA public TO dip_observer;
\\password dip_observer`,
    note: "The last line asks for a password in your own terminal. This account cannot read other sessions’ statistics, so DIP marks some findings as unavailable.",
  },
  MySQL: {
    flag: "mysql",
    sql: `CREATE USER 'dip_observer'@'%'
  IDENTIFIED BY RANDOM PASSWORD REQUIRE SSL;
GRANT SELECT (EVENT_NAME, COUNT_STAR)
  ON performance_schema.events_statements_summary_global_by_event_name
  TO 'dip_observer'@'%';
GRANT SELECT (VARIABLE_NAME, VARIABLE_VALUE)
  ON performance_schema.global_status
  TO 'dip_observer'@'%';
GRANT SELECT (SCHEMA_NAME, DIGEST, COUNT_STAR,
              SUM_TIMER_WAIT, FIRST_SEEN)
  ON performance_schema.events_statements_summary_by_digest
  TO 'dip_observer'@'%';`,
    note: "MySQL prints the new password once, in your own terminal. The account reads statement and status counters, and none of your tables.",
  },
};
type Engine = keyof typeof ENGINES;
const STEPS = [
  "Create an account",
  "Choose the engine",
  "Add a read-only account",
  "Start the agent",
  "See the first sample",
];

/** A click-through preview. It has no input fields and sends nothing. */
export function Connect({ home }: { home: string }) {
  const [step, go] = useState(0);
  const [engine, choose] = useState<Engine>("PostgreSQL");
  const [received, receive] = useState(false);
  useEffect(() => {
    receive(false);
    if (step < 4) return;
    const timer = setTimeout(() => receive(true), 3000);
    return () => clearTimeout(timer);
  }, [step]);
  const { flag, sql, note } = ENGINES[engine];
  return (
    <>
      <div className="intro">
        <h1>Connect your database</h1>
        <p>
          This is a preview of the setup. Sign-up isn’t open yet, and nothing
          you choose here is sent.
        </p>
      </div>
      <div className="story setup">
        <section>
          <ol aria-label="Setup steps">
            {STEPS.map((name, i) => (
              <li
                key={name}
                aria-current={i === step ? "step" : undefined}
                data-done={i < step || (i === 4 && received)}
              >
                {name}
              </li>
            ))}
          </ol>
          <div className="stage" aria-live="polite">
            <h2>{step === 4 && received ? "Connected" : STEPS[step]}</h2>
            {step === 0 && (
              <>
                <p>
                  You sign up with an email address and name your team. This
                  preview uses a sample account.
                </p>
                <dl>
                  <dt>Email</dt>
                  <dd>you@example.com</dd>
                  <dt>Team</dt>
                  <dd>Storefront</dd>
                </dl>
              </>
            )}
            {step === 1 && (
              <>
                <p>DIP supports PostgreSQL 16 and 18, and MySQL 8.4.</p>
                <div className="engines">
                  {(Object.keys(ENGINES) as Engine[]).map((name) => (
                    <button
                      key={name}
                      aria-pressed={name === engine}
                      onClick={() => choose(name)}
                    >
                      <Icon name="db" />
                      {name}
                    </button>
                  ))}
                </div>
              </>
            )}
            {step === 2 && (
              <>
                <p>
                  Your {engine} administrator runs this once. DIP never asks for
                  the password.
                </p>
                <pre tabIndex={0} aria-label={engine + " account"}>
                  {sql}
                </pre>
                <p>{note}</p>
              </>
            )}
            {step === 3 && (
              <>
                <p>
                  One command starts the agent next to your database. It asks
                  for the address and password there and keeps them on that
                  machine.
                </p>
                <pre tabIndex={0} aria-label="Planned install command">
                  {`docker run -it -v dip:/data dip-agent connect \\
  --engine ${flag} --token SAMPLE-TOKEN`}
                </pre>
                <p>
                  Planned command. The installer isn’t published, and the token
                  is a sample. A real token works for one database and can be
                  revoked.
                </p>
              </>
            )}
            {step === 4 &&
              (received ? (
                <>
                  <p>
                    This arrival is simulated. With a real agent, samples follow
                    every 15 seconds and findings start after about six minutes.
                  </p>
                  <a className="go" href={"#" + home}>
                    Open the demo database
                  </a>
                </>
              ) : (
                <p className="waiting">
                  Waiting for the agent. This page updates by itself.
                </p>
              ))}
          </div>
          <div className="controls">
            {step > 0 && <button onClick={() => go(step - 1)}>Back</button>}
            {step < 4 ? (
              <button className="go" onClick={() => go(step + 1)}>
                Continue
              </button>
            ) : (
              <button onClick={() => go(0)}>Start again</button>
            )}
          </div>
        </section>
        <section className="promise">
          <h2>
            <Icon name="lock" />
            What leaves your machine
          </h2>
          <p>
            Counts, timings and lock samples. Query text, table rows and the
            database password stay with you.
          </p>
          <h2>
            <Icon name="pulse" />
            What you open up
          </h2>
          <p>
            No inbound port. The agent makes one outgoing HTTPS connection and
            keeps samples in a local queue when the network drops.
          </p>
          <h2>
            <Icon name="clock" />
            What is still to come
          </h2>
          <p>
            Public sign-up and the one-command installer. The agent and the
            read-only accounts already run in this project.
          </p>
        </section>
      </div>
    </>
  );
}
