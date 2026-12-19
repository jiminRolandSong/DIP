import { useState } from "react";
import { get, stamp, useRead } from "./data";

type Reply = {
  source: "local_model" | "rules" | "insufficient";
  message: string;
  samples: string[];
  end: string;
};
function Answer({ topic }: { topic: string }) {
  const { data, error } = useRead((s) =>
    get<Reply>("copilot?topic=" + topic, s),
  );
  if (!data)
    return <p role="status">{error || "Reviewing the latest minute…"}</p>;
  return (
    <div aria-live="polite">
      <p>{data.message}</p>
      <span>
        {data.source === "local_model"
          ? "Local LLM · ranked evidence"
          : data.source === "rules"
            ? "Rule fallback"
            : "Insufficient data"}{" "}
        · through {stamp(data.end)} UTC
      </span>
      {!!data.samples.length && (
        <details>
          <summary>Rate samples ({data.samples.length})</summary>
          {data.samples.map((id) => (
            <p key={id}>
              <code>{id}</code>
            </p>
          ))}
        </details>
      )}
    </div>
  );
}
export function Copilot() {
  const [query, ask] = useState<{ topic: string; n: number }>();
  return (
    <details>
      <summary>DBA Copilot · Live rates</summary>
      <p>
        Review the latest minute independently of the selected snapshot. The
        optional local model orders verified observations.
      </p>
      <div className="controls">
        {["change", "investigate"].map((topic) => (
          <button
            key={topic}
            onClick={() => ask({ topic, n: (query?.n ?? 0) + 1 })}
          >
            {topic === "change" ? "What changed?" : "What should I check?"}
          </button>
        ))}
      </div>
      {query && <Answer key={query.n} topic={query.topic} />}
    </details>
  );
}
