import { Icon } from "./chrome";
import { useEffect, useRef, useState } from "react";
import type { S } from "./data";

export type Facts = Pick<S["Hit"], "rule_code"> & {
  details: Pick<S["Explanation"], "current" | "baseline">;
  evidence: Pick<
    S["Evidence"],
    "sample_id" | "slot_utc" | "window" | "lock_wait_count"
  >[];
};
interface Session {
  prompt(input: string, options: { signal: AbortSignal }): Promise<string>;
  destroy(): void;
}
interface LocalModel {
  availability(): Promise<string>;
  create(options: { signal: AbortSignal }): Promise<Session>;
}
const titles = {
  slowdown: "Calls took longer on average.",
  volume: "Call volume increased while average duration stayed stable.",
  possible_lock_contention:
    "Lock contention is possible. Sampled waits cannot identify a blocker.",
};
function choices({ rule_code, details, evidence }: Facts) {
  const { baseline: b, current: c } = details;
  const volume = rule_code === "volume";
  const before = volume ? b.calls_per_s : b.mean_ms;
  const after = volume ? c.calls_per_s : c.mean_ms;
  const unit = volume ? "calls/s" : "ms per call";
  if (
    before == null ||
    after == null ||
    before <= 0 ||
    !Number.isFinite(after / before) ||
    evidence.length !== 25 ||
    new Set(evidence.map((e) => e.sample_id)).size !== 25 ||
    evidence.some(
      (e, i) =>
        e.window !==
          (i < 20 ? "baseline" : i === 20 ? "boundary" : "current") ||
        !e.sample_id ||
        Date.parse(e.slot_utc) !== Date.parse(evidence[0].slot_utc) + 15000 * i,
    )
  )
    return [];
  const waits = evidence.flatMap((e, i) =>
    i > 20 && (e.lock_wait_count ?? 0) > 0 ? [i + 1] : [],
  );
  const lock = rule_code === "possible_lock_contention";
  if (lock && (waits.length < 2 || waits.length !== c.lock_samples)) return [];
  const refs = lock ? [1, 21, ...waits, 25] : [1, 21, 25];
  const suffix = lock
    ? " We observed lock waits in " + waits.length + " current samples."
    : "";
  const text = titles[rule_code] + " ";
  return [
    {
      sentence:
        text +
        "The average rose from " +
        before.toFixed(2) +
        " to " +
        after.toFixed(2) +
        " " +
        unit +
        "." +
        suffix,
      refs: [...new Set(refs)],
    },
    {
      sentence:
        text +
        "The current average was " +
        (after / before).toFixed(2) +
        "× the baseline (" +
        after.toFixed(2) +
        " " +
        unit +
        ")." +
        suffix,
      refs: [...new Set(refs)],
    },
  ];
}

// Only return a locally constructed sentence. Never interpolate model output.
async function choose(
  model: LocalModel,
  options: ReturnType<typeof choices>,
  signal: AbortSignal,
) {
  if ((await model.availability()) !== "available") throw Error();
  signal.throwIfAborted();
  const session = await model.create({ signal });
  try {
    signal.throwIfAborted();
    const input =
      "Choose the clearest explanation for a database operator. Return one exact JSON object from this list with sentence and refs. No markdown. " +
      JSON.stringify(options);
    const reply = await session.prompt(input, { signal });
    if (reply.length > 1024) throw Error();
    const index = options.findIndex((x) => JSON.stringify(x) === reply.trim());
    if (index < 0) throw Error();
    return index;
  } finally {
    session.destroy();
  }
}
export function Summary({ finding }: { finding: Facts }) {
  const options = choices(finding);
  const [state, set] = useState({ index: 0, status: "Rule summary" });
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  if (!options.length) return <p>Summary unavailable · incomplete evidence</p>;
  async function explain() {
    const model = (window as Window & { LanguageModel?: LocalModel })
      .LanguageModel;
    if (!model) {
      set({ index: 0, status: "Rule summary · local AI unavailable" });
      return;
    }
    const controller = new AbortController();
    active.current = controller;
    set({ index: 0, status: "Checking locally…" });
    let timer: number | undefined;
    try {
      const index = await Promise.race([
        choose(model, options, controller.signal),
        new Promise<never>((_, reject) => {
          timer = window.setTimeout(() => reject(Error()), 5000);
        }),
      ]);
      if (!controller.signal.aborted)
        set({ index, status: "AI selected · verified" });
    } catch {
      if (!controller.signal.aborted)
        set({
          index: 0,
          status: "Rule summary · AI unavailable or unverified",
        });
    } finally {
      clearTimeout(timer);
      controller.abort();
    }
  }
  const item = options[state.index];
  return (
    <aside className="explanation">
      <div className="line">
        <b role="status">{state.status}</b>
        <button
          disabled={state.status === "Checking locally…"}
          onClick={explain}
        >
          <Icon name="spark" /> Explain with local AI
        </button>
      </div>
      <p>{item.sentence}</p>
      <details>
        <summary>Evidence · {item.refs.map((i) => "#" + i).join(", ")}</summary>
        {item.refs.map((i) => {
          const e = finding.evidence[i - 1];
          return (
            <p key={i}>
              #{i} · {e.window} · {e.slot_utc} · <code>{e.sample_id}</code>
            </p>
          );
        })}
      </details>
    </aside>
  );
}
