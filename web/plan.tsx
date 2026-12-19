import { fmt, get, stamp, useRead } from "./data";

type Stage = { access: string; rows: number; cost: number; median_ms: number };
type Plan = { before: Stage; after: Stage; measured_at: string };

export function PlanLab() {
  const { data, error } = useRead((s) => get<Plan>("plan", s));
  if (!data)
    return (
      <section>
        <h2>Index lab</h2>
        {error
          ? "No verified comparison. Run the isolated benchmark."
          : "Loading comparison…"}
      </section>
    );
  const { before, after } = data;
  const peak = Math.max(before.rows, after.rows, 1);
  return (
    <section aria-label="Index lab">
      <div className="line">
        <h2>Index lab</h2>
        <span>Synthetic · {stamp(data.measured_at)} UTC</span>
      </div>
      <p>
        {before.access === "ALL"
          ? "Full table scan detected."
          : "No full table scan detected."}{" "}
        Candidate tested on a temporary table · B-tree on buyer for an equality
        filter.
      </p>
      <div className="planGrid">
        {[before, after].map((step, i) => (
          <div key={i}>
            <b>{i ? "With index" : "Baseline"}</b>
            <h3 className={step.access === "ALL" ? "warn" : "ok"}>
              {step.access === "ALL" ? "Full scan" : step.access} → SUM
            </h3>
            <meter
              min="0"
              max={peak}
              value={step.rows}
              aria-label="Estimated rows"
            />
            <p>
              {fmt(step.rows)} estimated rows · {fmt(step.cost)} optimizer cost
            </p>
            <strong>{fmt(step.median_ms)} ms</strong> median round trip
          </div>
        ))}
      </div>
      <p>
        11 warm runs per plan · Identical result on 10,000 rows. Storage and
        write overhead were not measured.
      </p>
    </section>
  );
}
