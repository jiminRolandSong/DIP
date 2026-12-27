import { FINDINGS, ago, statusOf, type Reading, type View } from "./live";
import type { ReactNode } from "react";

export function Page({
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
export function Numbers({ values }: { values: [string, string | number][] }) {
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

type Metric = number | null;
export type Extra = {
  limited?: boolean;
  review?: string;
  week?: [number, number, number, number, number][];
  comparisons?: ([Metric, Metric, Metric, Metric, number] | null)[];
  measured?: {
    health: Record<string, Metric | string>;
    scope: string;
    counts: Record<string, Metric> | null;
    partial: boolean;
    links: [number, number, Metric, boolean, Metric][];
  } | null;
};
const value = (n: Metric | string, unit = "") =>
  n == null
    ? "—"
    : (typeof n === "number"
        ? n.toLocaleString("en-US", { maximumFractionDigits: 2 })
        : n) + unit;

export function Comparison({
  row,
}: {
  row?: NonNullable<Extra["comparisons"]>[number];
}) {
  if (!row) return <p>Database comparison unavailable for this window.</p>;
  const [before, during, change, peak, full] = row;
  return (
    <section>
      <h2>Database evidence</h2>
      <p>
        Mean TPS {value(before)} → {value(during)} ({value(change, "%")}). Rates
        require complete intervals.
      </p>
      <p>
        Peak lock waiters {value(peak)} · {full} of 4 current samples had
        database-wide visibility. Overlap cannot establish cause.
      </p>
    </section>
  );
}

function Daily({ week }: { week: View["week"] }) {
  if (!week?.length)
    return (
      <section>
        Weekly coverage unavailable. Waiting for retained gateway samples.
      </section>
    );
  const total = (i: number) => week.reduce((n, d) => n + d[i], 0);
  return (
    <>
      <Numbers
        values={[
          ["Slots in scope", total(0)],
          ["Received", total(1)],
          ["Unavailable", total(1) - total(2)],
          ["Missing", total(0) - total(1)],
        ]}
      />
      <section>
        <h2>Rolling coverage · newest first</h2>
        <p>
          Up to seven days from the first retained observation. The current slot
          may still arrive. Coverage measures telemetry, not uptime.
        </p>
        {week.map(([expected, samples, available, full, waiting], i) => (
          <div key={i}>
            <h3>
              {i * 24}–{(i + 1) * 24} h ago {expected < 5760 && "· partial"}
            </h3>
            <meter
              aria-label={`Available samples, day ${i + 1}`}
              max={expected}
              value={available}
            />
            <p>
              {available} available · {samples} received / {expected} expected ·{" "}
              {full
                ? `waiters in ${waiting} of ${full} database-wide samples`
                : "no database-wide session coverage"}
            </p>
          </div>
        ))}
      </section>
    </>
  );
}

function EvidenceLog({ view, advisor }: { view: View; advisor: boolean }) {
  const events = view.incidents ?? [];
  const current = view.points.at(-1);
  return (
    <>
      <section>
        <h2>
          {advisor
            ? "Evidence only · no AI request"
            : "Read-only detection history"}
        </h2>
        <p>
          Last 24 h at most · up to 20 query episodes and 10 heartbeat gaps
          since restart. Private acknowledgements and deliveries are excluded.
        </p>
        {advisor && (
          <p>
            External review requires an owner’s consent for each request in
            their private Workspace.
          </p>
        )}
        {!events.length && <p>No retained query findings.</p>}
      </section>
      {advisor && current && current[0] < 45 && (
        <section>
          <h2>Latest observation · {ago(current[0])}</h2>
          <p>
            Database TPS{" "}
            {value(
              current[3] == null || current[4] == null
                ? null
                : current[3] + current[4],
            )}{" "}
            · active {value(current[1])} · lock waits {value(current[2])}
          </p>
          <p>
            Session scope · {view.measured?.scope ?? "unavailable"} · — means
            unknown. Earlier incidents have their own evidence windows.
          </p>
          <a href="#locks">Inspect current blockers →</a>
        </section>
      )}
      {events
        .slice(0, advisor ? 1 : 20)
        .map(([start, end, code, id, a, b, c, d, locks], i) => (
          <section key={i}>
            <h2>
              {FINDINGS[code].title} · Query {id}
            </h2>
            <p>
              First detected {ago(start)} · last {ago(end)}
            </p>
            <p>
              {value(a)} → {value(b)} calls/s · {value(c)} → {value(d)} ms ·{" "}
              {value(locks)} sampled lock waits
            </p>
            {advisor && (
              <>
                <p>
                  {FINDINGS[code].why} {FINDINGS[code].next}
                </p>
                <Comparison row={view.comparisons?.[i]} />
              </>
            )}
            <a href="#replay">Browse retained incident windows →</a>
          </section>
        ))}
      {view.outages?.map(([start, end, count, expected], i) => (
        <section key={i}>
          <h2>Heartbeat gap · {ago(start)}</h2>
          <p>
            Contact resumed {ago(end)} · {count} of {expected} intervening slots
            received.
          </p>
        </section>
      ))}
    </>
  );
}

function Snapshot({ view, mode }: { view: View; mode: string }) {
  const m = view.measured;
  const point = view.points.at(-1);
  if (!m || !point || point[0] >= 45)
    return (
      <section>
        Current measurement unavailable. Check sample age and Agent support.
      </section>
    );
  const { health: h, counts: c, links, scope, partial } = m;
  if (mode === "health")
    return (
      <>
        <Numbers
          values={[
            ["DB connections", value(h.connections)],
            ["Server limit", value(h.max_connections)],
            ["Cache hits", value(h.cache_hit_pct, "%")],
            ["Uptime", value(h.uptime_seconds, " s")],
          ]}
        />
        <section>
          <h2>Database counters · {h.status}</h2>
          <p>
            Interval quality · {h.quality ?? "comparable"} · — means unavailable
            or no denominator.
          </p>
          <p>
            Deadlocks {value(h.deadlocks)} · Temporary files{" "}
            {value(h.temp_files)} · Temporary bytes {value(h.temp_bytes)}
          </p>
          <p>
            Database size {value(h.bytes, " B")} ·{" "}
            {h.size_error ??
              (h.size_age != null
                ? ago(Number(h.size_age) + point[0])
                : "no recent size reading")}
          </p>
        </section>
      </>
    );
  if (!c) return <section>Session evidence unavailable · {scope}</section>;
  return (
    <>
      <section>
        <h2>
          {scope === "database"
            ? "Database-wide clients"
            : "Limited visibility · visible clients only"}
        </h2>
        <p>
          Observer excluded · {ago(point[0])} · long work ≥ 60 s · — means
          unknown.
        </p>
      </section>
      {mode === "sessions" && (
        <>
          <Numbers
            values={[
              ["Running", value(c.running)],
              ["Idle", value(c.idle)],
              ["Idle in transaction", value(c.idle_tx)],
              ["Other", value(c.other)],
            ]}
          />
          <section>
            <h2>Long-running work</h2>
            <p>
              {value(c.long_queries)} long queries · oldest running query{" "}
              {value(c.oldest_query_s, " s")}
            </p>
            <p>
              {value(c.long_transactions)} long transactions · oldest open
              transaction {value(c.oldest_transaction_s, " s")}
            </p>
          </section>
        </>
      )}
      <section>
        <h2>{value(c.lock_waiters)} lock waiters</h2>
        <p>
          Direct blocker → waiter · labels expire with this sample.{" "}
          {partial && "Partial graph · some relationships are unavailable."}
        </p>
        {links.map(([a, b, ms, idle, age]) => (
          <div key={a + "-" + b} className="lock-edge">
            <strong>
              S{a} → S{b}
            </strong>
            <span>
              {value(ms, " ms")} wait · {idle && "idle in transaction · "}
              transaction age {value(age, " s")}
            </span>
          </div>
        ))}
        {!links.length && <p>No visible blocking edges.</p>}
      </section>
    </>
  );
}

export function Measured({
  reading,
  mode,
  title,
}: {
  reading: Reading;
  mode: string;
  title: string;
}) {
  const { view } = reading;
  return (
    <Page
      title={title}
      note={`Railway · synthetic PostgreSQL · ${statusOf(reading)} · gateway history ${view.since == null ? "unknown" : "started " + ago(view.since)}`}
    >
      {reading.offline || !reading.reads ? (
        <section>Feed unavailable</section>
      ) : mode === "weekly" ? (
        <>
          <Daily week={view.week} />
          {view.review && (
            <section>
              <h2>Next check</h2>
              {view.review}
            </section>
          )}
        </>
      ) : mode === "notices" || mode === "advisor" ? (
        <EvidenceLog view={view} advisor={mode === "advisor"} />
      ) : (
        <Snapshot mode={mode} view={view} />
      )}
    </Page>
  );
}
