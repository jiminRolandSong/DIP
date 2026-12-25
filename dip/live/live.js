"use strict";
const el = (id) => document.getElementById(id);
const svg = document.querySelector("svg");
function render({ heartbeat, points }, offline = false) {
  const latest = points.at(-1);
  const recent = latest && latest[0] < 45;
  const live =
    recent && latest[1] !== null && heartbeat !== null && heartbeat < 45;
  el("status").dataset.live = Boolean(live);
  el("status").textContent = offline
    ? "Connection lost"
    : live
      ? "Live"
      : !latest
        ? "Waiting for samples"
        : !recent
          ? "Stale sample"
          : latest[1] === null
            ? "Activity unavailable"
            : "Heartbeat delayed";
  el("beat").textContent = heartbeat === null ? "—" : heartbeat + "s ago";
  el("active").textContent = recent ? (latest[1] ?? "—") : "—";
  el("waits").textContent = recent ? (latest[2] ?? "—") : "—";
  const peak = Math.max(1, ...points.flatMap((p) => p.slice(1)));
  svg.replaceChildren();
  for (const [age, active, waiting] of points) {
    if (active === null) continue;
    const x = 20 * (39 - Math.floor(age / 15));
    for (const [offset, value, fill] of [
      [1, active, "#65edce"],
      [9, waiting, "#ffc577"],
    ]) {
      const rect = document.createElementNS(svg.namespaceURI, "rect");
      const height = (200 * value) / peak;
      const title = document.createElementNS(svg.namespaceURI, "title");
      title.textContent =
        age + "s ago · " + active + " active · " + waiting + " waiting";
      rect.append(title);
      for (const [key, v] of Object.entries({
        x: x + offset,
        y: 200 - height,
        width: 7,
        height,
        fill,
        rx: 1,
      }))
        rect.setAttribute(key, v);
      svg.append(rect);
    }
  }
  el("peak").textContent = svg.childElementCount ? peak : "";
  el("empty").textContent = svg.childElementCount
    ? ""
    : offline
      ? "Reconnecting…"
      : latest
        ? "No activity measurements available"
        : "Waiting for a sample";
  el("note").textContent = offline
    ? "Unable to reach the gateway. Retrying automatically."
    : "Updated every 5 seconds · Gaps indicate missing or restricted readings.";
}
async function poll() {
  if (document.hidden) return setTimeout(poll, 5000);
  try {
    const response = await fetch("/live.json", {
      credentials: "omit",
      signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) throw Error();
    render(await response.json());
  } catch {
    render({ heartbeat: null, points: [] }, true);
  }
  setTimeout(poll, 5000);
}
poll();
