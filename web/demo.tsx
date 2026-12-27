import { Measured } from "./demo/measured";
import {
  Advisor,
  Checkout,
  Delivery,
  Diagnostics,
  History,
  Notices,
  Queries,
  Recorded,
  Weekly,
} from "./demo/showcase";
import { useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Icon } from "./chrome";
import { Connect } from "./demo/connect";
import { Incidents } from "./demo/incidents";
import { AgentReplay, Benchmarks } from "./demo/investigations";
import { AccessDemo, Forecast, IndexLab } from "./demo/labs";
import { Live, useFeed, type Reading } from "./demo/live";
import { LiveAgent, LiveForecast, LiveIncidents } from "./demo/now";
import { Workspace } from "./demo/workspace";

// Only the hosted page names a feed. The offline build has no connection.
const feed = document.documentElement.dataset.feed;
const REPOSITORY = "https://github.com/jiminRolandSong/DIP";

type Page = {
  id: string;
  title: string;
  icon: Parameters<typeof Icon>[0]["name"];
  kind: string;
  replay?: boolean;
  view: ReactNode;
  live?: (reading: Reading) => ReactNode; // Shown first when a feed exists.
};
const groups: [string, Page[]][] = [
  [
    "Monitoring",
    [
      {
        id: "health",
        title: "Database health",
        icon: "pulse",
        kind: "Simulation",
        live: (reading) => (
          <Measured reading={reading} mode="health" title="Database health" />
        ),
        view: <Checkout mode="health" />,
      },
      {
        id: "queries",
        title: "Query performance",
        icon: "bars",
        kind: "Simulation",
        view: <Queries />,
        live: (reading) => <Queries reading={reading} />,
      },
      {
        id: "sessions",
        title: "Sessions",
        icon: "db",
        kind: "Simulation",
        live: (reading) => (
          <Measured reading={reading} mode="sessions" title="Sessions" />
        ),
        view: <Checkout mode="sessions" />,
      },
      {
        id: "locks",
        title: "Locks & blocking",
        icon: "lock",
        kind: "Simulation",
        live: (reading) => (
          <Measured reading={reading} mode="locks" title="Locks & blocking" />
        ),
        view: <Checkout mode="locks" />,
      },
    ],
  ],
  [
    "Investigation",
    [
      {
        id: "incidents",
        title: "Incidents",
        icon: "scan",
        kind: "Fixed example",
        view: <Incidents />,
        live: (reading) => <LiveIncidents reading={reading} />,
      },
      {
        id: "replay",
        title: "Incident replay",
        icon: "clock",
        kind: "Simulation",
        replay: true,
        view: <Checkout mode="replay" />,
        live: (reading) => <Recorded reading={reading} />,
      },
      {
        id: "forecast",
        title: "Forecast",
        icon: "spark",
        kind: "Fixed example",
        view: <Forecast />,
        live: (reading) => <LiveForecast reading={reading} />,
      },
      {
        id: "history",
        title: "Sample history",
        icon: "bars",
        kind: "Simulation",
        view: <History />,
        live: (reading) => <History reading={reading} />,
      },
    ],
  ],
  [
    "Intelligence",
    [
      {
        id: "advisor",
        title: "AI Advisor",
        icon: "spark",
        kind: "Simulation",
        live: (reading) => (
          <Measured reading={reading} mode="advisor" title="AI Advisor" />
        ),
        view: <Advisor />,
      },
      {
        id: "weekly",
        title: "Weekly reports",
        icon: "bars",
        kind: "Simulation",
        live: (reading) => (
          <Measured reading={reading} mode="weekly" title="Weekly reports" />
        ),
        view: <Weekly />,
      },
    ],
  ],
  [
    "Management",
    [
      {
        id: "workspace",
        title: "Databases",
        icon: "db",
        kind: "Simulation",
        view: <Workspace />,
        live: (reading) => <LiveAgent reading={reading} />,
      },
      {
        id: "notices",
        title: "Notification center",
        icon: "scan",
        kind: "Simulation",
        live: (reading) => (
          <Measured
            reading={reading}
            mode="notices"
            title="Notification center"
          />
        ),
        view: <Notices />,
      },
      {
        id: "delivery",
        title: "Agents",
        icon: "pulse",
        kind: "Simulation",
        view: <Delivery />,
        live: (reading) => <Diagnostics reading={reading} />,
      },
      {
        id: "access",
        title: "Team access",
        icon: "lock",
        kind: "Simulation",
        view: <AccessDemo />,
      },
      {
        id: "settings",
        title: "Settings",
        icon: "sun",
        kind: "Display preferences",
        view: null,
      },
    ],
  ],
  [
    "Labs",
    [
      {
        id: "index",
        title: "Index lab",
        icon: "search",
        kind: "Recorded lab run",
        view: <IndexLab />,
      },
      {
        id: "benchmarks",
        title: "Benchmarks",
        icon: "bars",
        kind: "Recorded lab run",
        view: <Benchmarks />,
      },
      {
        id: "agents",
        title: "Outage replay",
        icon: "clock",
        kind: "Simulation",
        view: <AgentReplay />,
      },
    ],
  ],
];
if (feed)
  groups[0][1].unshift({
    id: "live",
    title: "Overview",
    icon: "pulse",
    kind: "",
    view: null,
    live: (reading) => <Live reading={reading} />,
  });
const home = feed ? "live" : "incidents";
const connect: Page = {
  id: "connect",
  title: "Connect your database",
  icon: "plus",
  kind: "Preview",
  view: <Connect home={home} />,
};
const pages = [...groups.flatMap(([, items]) => items), connect];
const EXAMPLE = "/example";
function selected() {
  const [id, rest] = location.hash.slice(1).split("/");
  const page =
    pages.find((p) => p.id === id) ?? pages.find((p) => p.id === home)!;
  return {
    page,
    live: feed && (!page.kind || rest !== "example") ? page.live : undefined,
  };
}

function Site() {
  const [{ page, live }, change] = useState(selected);
  const reading = useFeed(feed ?? "", Boolean(live));
  const [light, toggle] = useState(false);
  const [closed, collapse] = useState<string[]>([]);
  const [menu, expand] = useState(false);
  const [compact, density] = useState(false);
  function setLight(next: boolean) {
    document.documentElement.classList.toggle("light", next);
    toggle(next);
  }
  useEffect(() => {
    const route = () => {
      const target = selected();
      change(target);
      collapse((old) =>
        old.filter(
          (name) =>
            !groups.some(
              ([group, items]) => name === group && items.includes(target.page),
            ),
        ),
      );
      expand(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  return (
    <div className="site" data-compact={compact}>
      <div className="rail">
        <a className="mark" href={"#" + home} aria-label="DIP home">
          <svg width="30" height="32" viewBox="0 0 34 36" aria-hidden="true">
            <path className="low" d="m1 21 16 8 16-8v6l-16 8-16-8z" />
            <path className="mid" d="m1 12 16 8 16-8v6l-16 8-16-8z" />
            <path className="top" d="M1 8 17 0l16 8-16 9z" />
          </svg>
          <strong>DIP</strong>
        </a>
        <a
          className="join"
          href="#connect"
          aria-current={page === connect ? "page" : undefined}
        >
          <Icon name="plus" />
          {connect.title}
        </a>
        <button
          className="menuToggle"
          aria-expanded={menu}
          onClick={() => expand(!menu)}
        >
          {menu ? "Close menu" : "All pages"}
        </button>
        <nav
          aria-label="Pages"
          data-expanded={menu}
          onClick={(e) => {
            if ((e.target as Element).closest("a")) expand(false);
          }}
        >
          {groups.map(([name, items]) => (
            <div key={name}>
              <button
                className="groupToggle"
                aria-expanded={!closed.includes(name)}
                onClick={() =>
                  collapse((old) =>
                    old.includes(name)
                      ? old.filter((n) => n !== name)
                      : [...old, name],
                  )
                }
              >
                {name}
              </button>
              {items.map(({ id, title, icon }) => (
                <a
                  key={id}
                  href={"#" + id}
                  data-hidden={closed.includes(name)}
                  aria-current={page.id === id ? "page" : undefined}
                >
                  <Icon name={icon} />
                  {title}
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="foot">
          <button
            className="theme"
            aria-label={light ? "Use dark theme" : "Use light theme"}
            onClick={() => setLight(!light)}
          >
            <Icon name={light ? "moon" : "sun"} />
          </button>
          <a href={REPOSITORY}>GitHub ↗</a>
        </div>
      </div>
      <main className="demo">
        {page.id === "live" && (
          <div className="discover">
            <strong>Explore DIP</strong>
            <a href="#queries">Rank queries</a>
            <a href="#replay/example">Replay a slowdown</a>
            <a href="#advisor">Try AI review</a>
            <a href="#weekly">See a weekly report</a>
          </div>
        )}
        {page.kind && (
          <div className="kind">
            {feed && page.live ? (
              <nav aria-label="Data source">
                <a
                  href={"#" + page.id}
                  aria-current={live ? "true" : undefined}
                >
                  {page.replay ? "Recorded windows" : "Live data"}
                </a>
                <a
                  href={"#" + page.id + EXAMPLE}
                  aria-current={live ? undefined : "true"}
                >
                  {page.kind}
                </a>
              </nav>
            ) : (
              <p>{page.kind}</p>
            )}
          </div>
        )}
        {page.id === "settings" ? (
          <div className="explore">
            <h1>Settings</h1>
            <p>Display changes last until reload.</p>
            <section>
              <h2>Appearance</h2>
              <div className="controls">
                <button aria-pressed={!light} onClick={() => setLight(false)}>
                  Dark
                </button>
                <button aria-pressed={light} onClick={() => setLight(true)}>
                  Light
                </button>
                <button
                  aria-pressed={compact}
                  onClick={() => density(!compact)}
                >
                  Compact sidebar
                </button>
              </div>
            </section>
            <section>
              <h2>Data sources</h2>
              <p>
                Live data comes from one synthetic PostgreSQL database. Recorded
                windows show earlier measurements. Simulations run entirely in
                the browser.
              </p>
              <p>External AI is disabled on the public site.</p>
            </section>
          </div>
        ) : live ? (
          live(reading)
        ) : (
          page.view
        )}
        {live && reading.view.limited && (
          <p>Response size limit reached. Older history may be omitted.</p>
        )}
        <footer>
          <p>
            {live
              ? "One agent watches one synthetic PostgreSQL database. Every number comes from a sample that DIP accepted. History resets when the gateway restarts."
              : "Browser-only example. No database connection or external AI request."}
          </p>
          <span>DIP 2.0</span>
        </footer>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<Site />);
