import { useEffect, useState } from "react";
import type { components } from "./api";
export type S = components["schemas"];
export type Span = { from: string; to: string };
export function span(minutes: number, time = Date.now() - 5000): Span {
  const end = Math.floor(time / 15000) * 15000;
  return {
    from: new Date(end - minutes * 60000).toISOString(),
    to: new Date(end).toISOString(),
  };
}
export const time = (s: string) => new Date(s).toISOString().slice(11, 19);
export const stamp = (s: string) =>
  new Date(s).toISOString().slice(0, 19).replace("T", " ");
export const fmt = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: 2 });
export const label = (s: string) => s.replaceAll("_", " ");
export async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const r = await fetch(
    (location.pathname.startsWith("/mysql/") ? "/mysql" : "") +
      "/api/v1/" +
      path,
    {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    },
  );
  if (r.status === 401 && document.body.dataset.portal === "true")
    location.replace("/");
  if (!r.ok && !(path === "health" && r.status === 503))
    throw Error(r.status === 404 ? "Record expired or unknown" : "Read failed");
  return r.json();
}
type Pages = {
  metrics: S["Page"];
  queries: S["Rankings"];
  findings: S["Reports"];
} & Record<`queries/${string}`, S["Timeline"]>;
export async function pages<K extends keyof Pages>(
  path: K,
  range: Span,
  signal: AbortSignal,
) {
  const read = (params: Record<string, string>) =>
    get<Pages[K]>(
      path + "?" + new URLSearchParams({ ...params, limit: "100" }),
      signal,
    );
  const result = await read(range);
  for (let i = 1; result.next_cursor; i++) {
    if (i >= 4) throw Error("Page limit");
    const next = await read({ cursor: result.next_cursor });
    if (next.start !== result.start || next.end !== result.end)
      throw Error("Window changed");
    result.items = [...result.items, ...next.items] as Pages[K]["items"];
    result.next_cursor = next.next_cursor;
  }
  return result;
}
// Callers remount the view on a new snapshot or selection.
export function useRead<T>(
  load: (signal: AbortSignal) => Promise<T>,
  poll = false,
) {
  const [state, set] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    const controller = new AbortController();
    let timer: number;
    async function refresh() {
      try {
        const data = await load(controller.signal);
        if (!controller.signal.aborted) set({ data });
      } catch (e) {
        if (!controller.signal.aborted)
          set({
            error:
              e instanceof Error && e.message === "Record expired or unknown"
                ? e.message
                : "Data unavailable. Refresh to retry.",
          });
      }
      if (poll && !controller.signal.aborted)
        timer = window.setTimeout(refresh, 15000);
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, []);
  return state;
}
