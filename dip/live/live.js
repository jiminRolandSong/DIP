"use strict";
const el = (id) => document.getElementById(id);
const EVERY = 15000; // The agent samples every 15 seconds. Faster reads add nothing.
const FINDINGS = {
  lock: [
    "Possible lock contention",
    "Calls got slower while sessions waited on locks. A sampled wait does not name the blocker.",
  ],
  slower: [
    "Statements got slower",
    "The same query takes at least twice as long as in the previous five minutes.",
  ],
  volume: [
    "More calls, same speed",
    "The call rate at least doubled while the time per call stayed level.",
  ],
  clear: [
    "No significant change",
    "The last minute matches the previous five.",
  ],
  unknown: [
    "Not enough evidence",
    "The rules need six minutes of continuous samples with enough calls.",
  ],
};
const PHASES = {
  baseline: "Baseline",
  surge: "Transaction surge",
  latency: "Heavier query",
  contention: "Lock contention",
  recovery: "Recovery",
  idle: "Idle",
};

const signalOf = (codes) =>
  !codes
    ? "unknown"
    : (["lock", "slower", "volume"].find((code) => codes.includes(code)) ??
      "clear");
const number = (value, digits = 0) =>
  value === null || value === undefined ? "—" : value.toFixed(digits);

function bar(svg, x, width, top, height, tone, text) {
  const rect = document.createElementNS(svg.namespaceURI, "rect");
  const title = document.createElementNS(svg.namespaceURI, "title");
  title.textContent = text;
  rect.append(title);
  rect.setAttribute("class", tone);
  for (const [key, value] of Object.entries({ x, y: top, width, height }))
    rect.setAttribute(key, value);
  svg.append(rect);
}

function chart(id, points, series, empty) {
  const svg = el(id);
  const known = points.filter((p) => p[series[0][0]] !== null);
  const peak = Math.max(
    1,
    ...known.flatMap((p) => series.map(([field]) => p[field])),
  );
  svg.replaceChildren();
  for (const p of known) {
    const x = 20 * (39 - Math.min(39, Math.floor(p[0] / 15)));
    const text =
      p[0] +
      "s ago · " +
      series.map(([field, , name]) => p[field] + " " + name).join(" · ");
    series.forEach(([field, tone], i) => {
      const width = 16 / series.length;
      const height = (200 * p[field]) / peak;
      bar(svg, x + 2 + i * width, width - 1, 200 - height, height, tone, text);
    });
  }
  el(id + "-peak").textContent = known.length
    ? Number(peak.toFixed(peak < 10 ? 1 : 0))
    : "";
  el(id + "-empty").textContent = known.length ? "" : empty;
}

function render(
  { heartbeat, agent, points, schedule, clock, quiet },
  offline = false,
) {
  const latest = points.at(-1);
  const recent = latest && latest[0] < 45;
  const beating = heartbeat !== null && heartbeat < 45;
  const live = recent && latest[1] !== null && beating;
  el("status").dataset.live = Boolean(live);
  el("status").textContent = offline
    ? "Connection lost"
    : live
      ? "Live"
      : !latest
        ? "Waiting for samples"
        : !recent
          ? "Stale sample"
          : !beating
            ? "Heartbeat delayed"
            : latest[3] != null
              ? "Live, limited access"
              : "Activity unavailable";
  const [, active, waits, tps, , mean, codes] = recent ? latest : [];
  el("tps").textContent = number(tps, 1);
  el("active").textContent = number(active);
  el("waits").textContent = number(waits);
  el("mean").textContent =
    recent && !offline && quiet && mean === null
      ? "No completed statements"
      : number(mean, mean < 0.1 ? 3 : mean < 100 ? 1 : 0) +
        (mean >= 0 && mean !== null ? " ms" : "");
  const signal = recent ? signalOf(codes) : "unknown";
  el("finding").dataset.signal = signal;
  el("signal").textContent = latest
    ? recent
      ? FINDINGS[signal][0]
      : "No current samples"
    : "Waiting for samples";
  el("reason").textContent = recent ? FINDINGS[signal][1] : "";
  if (
    recent &&
    !offline &&
    (clock === "unstable" || (clock === "relative" && codes === null))
  ) {
    el("signal").textContent =
      clock === "relative"
        ? "Live rates are available"
        : "Waiting for stable samples";
    el("reason").textContent =
      clock === "relative"
        ? "Incident analysis needs six steady minutes of samples."
        : "Rates and incident analysis are paused until sample timing is stable.";
  }
  el("calendar").hidden = !schedule;
  if (schedule) {
    el("phase").textContent = PHASES[schedule[0]] ?? "Unknown";
    el("next").textContent =
      "Planned for " + Math.ceil(schedule[1] / 60) + " more min";
  }

  const missing = offline
    ? "Reconnecting…"
    : latest
      ? "No measurements available"
      : "Waiting for a sample";
  chart("rate", points, [[3, "active", "transactions/s"]], missing);
  chart(
    "sessions",
    points,
    [
      [1, "active", "active"],
      [2, "waiting", "waiting"],
    ],
    missing,
  );
  const strip = el("strip");
  strip.replaceChildren();
  for (const p of points) {
    const tone = signalOf(p[6]);
    if (tone !== "unknown")
      bar(
        strip,
        20 * (39 - Math.min(39, Math.floor(p[0] / 15))),
        20,
        0,
        12,
        tone,
        p[0] + "s ago · " + FINDINGS[tone][0],
      );
  }

  el("beat").textContent = heartbeat === null ? "—" : heartbeat + "s ago";
  const [state, queued, dropped, broken] = agent ?? [];
  el("collection").textContent = !agent
    ? "—"
    : broken
      ? "Local queue failed"
      : state === "available"
        ? "Working"
        : state === "starting"
          ? "Starting"
          : "Database unavailable";
  el("queued").textContent = number(queued);
  el("dropped").textContent = number(dropped);
  el("note").textContent = offline
    ? "Unable to reach the gateway. Retrying automatically."
    : "Updated every 15 seconds while this tab is visible. Gaps are missing or restricted readings.";
}

let timer;
let last = -Infinity;
let failures = 0;
async function poll() {
  clearTimeout(timer);
  if (document.hidden) return; // visibilitychange resumes.
  last = performance.now();
  try {
    const response = await fetch("/live.json", {
      credentials: "omit",
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw Error();
    render(await response.json());
    failures = 0;
  } catch {
    failures++;
    render({ heartbeat: null, agent: null, points: [], schedule: null }, true);
  }
  // Back off to a minute during an outage or an exhausted daily quota.
  clearTimeout(timer);
  timer = setTimeout(poll, EVERY * Math.min(4, 2 ** Math.max(0, failures - 1)));
}
document.addEventListener("visibilitychange", () => {
  clearTimeout(timer);
  if (!document.hidden)
    timer = setTimeout(poll, Math.max(0, last + EVERY - performance.now()));
});
poll();
