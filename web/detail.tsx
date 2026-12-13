import { Summary } from "./summary";
import { useEffect, useRef } from "react";
import { fmt, get, label, pages, S, Span, stamp, time, useRead } from "./data";

export type Selection = { kind: "queries" | "findings"; id: string };
function Timeline({ id, range }: { id: string; range: Span }) {
  const { data, error } = useRead((s) =>
    pages(`queries/${encodeURIComponent(id)}`, range, s),
  );
  if (!data) return <p>{error || "Loading timeline…"}</p>;
  return (
    <>
      <p>
        {stamp(range.from)} – {stamp(range.to)} UTC
      </p>
      <code>{id}</code>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>UTC</th>
              <th>Calls</th>
              <th>Mean ms</th>
              <th>Lock waits</th>
              <th>Coverage</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((r) => (
              <tr key={r.slot_utc}>
                <td>{time(r.slot_utc)}</td>
                <td>{fmt(r.interval?.calls)}</td>
                <td>{fmt(r.interval?.mean_ms)}</td>
                <td>{fmt(r.lock_wait_count)}</td>
                <td>{label(r.reason || "available")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
function Evidence({ id }: { id: string }) {
  const { data: r, error } = useRead((s) =>
    get<S["Detail"]>("findings/" + encodeURIComponent(id), s),
  );
  if (!r) return <p>{error || "Loading evidence…"}</p>;
  const d = r.details;
  return (
    <>
      <h3>
        {label(r.rule_code)} · v{r.rule_version}
      </h3>
      <code>{r.group_id}</code>
      <Summary finding={r} />
      <p>
        Baseline from {stamp(r.start_at)} UTC
        <br />
        Current from {stamp(r.current_start)} to {stamp(r.end_at)} UTC
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Window</th>
              <th>Calls</th>
              <th>Exec ms</th>
              <th>Mean ms</th>
              <th>Calls/s</th>
              <th>Lock samples</th>
            </tr>
          </thead>
          <tbody>
            {(["baseline", "current"] as const).map((k) => (
              <tr key={k}>
                <td>{k}</td>
                {[
                  d[k].calls,
                  d[k].execution_ms,
                  d[k].mean_ms,
                  d[k].calls_per_s,
                  d[k].lock_samples,
                ].map((n, i) => (
                  <td key={i}>{fmt(n)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Mean (execution ms ÷ calls) {fmt(d.mean_ratio)}× · Rate (calls ÷
        seconds) {fmt(d.rate_ratio)}× · Change {fmt(d.change_ms_per_s)} ms/s
      </p>
      <p>
        Thresholds ·{" "}
        {Object.entries(d.thresholds)
          .map(([k, v]) => label(k) + " " + v)
          .join(" · ")}
      </p>
      <h3>Alternative</h3>
      {d.alternative}
      <h3>Next check</h3>
      {d.next_check}
      <p>{d.caveat}</p>
      <details>
        <summary>Input samples ({r.evidence.length})</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>UTC</th>
                <th>Window</th>
                <th>Elapsed s</th>
                <th>Calls ∑</th>
                <th>Exec ms ∑</th>
                <th>Waits</th>
                <th>Sample ID</th>
              </tr>
            </thead>
            <tbody>
              {r.evidence.map((e) => (
                <tr key={e.sample_id}>
                  <td>{time(e.slot_utc)}</td>
                  <td>{e.window}</td>
                  <td>{e.elapsed_seconds}</td>
                  <td>{e.calls}</td>
                  <td>{e.total_exec_ms}</td>
                  <td>{fmt(e.lock_wait_count)}</td>
                  <td>{e.sample_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
export function Detail({
  selection,
  range,
  close,
}: {
  selection: Selection;
  range: Span;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  const group = selection.kind === "queries";
  return (
    <dialog ref={ref} onClose={close} aria-labelledby="title">
      <div className="line">
        <h2 id="title">{group ? "Group timeline" : "Finding evidence"}</h2>
        <button onClick={() => ref.current?.close()}>Close ×</button>
      </div>
      {group ? (
        <Timeline id={selection.id} range={range} />
      ) : (
        <Evidence id={selection.id} />
      )}
    </dialog>
  );
}
