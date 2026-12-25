import { useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Icon } from "./chrome";
import { Incidents } from "./demo/incidents";
import { AgentReplay, Benchmarks } from "./demo/investigations";
import { AccessDemo, Forecast, IndexLab } from "./demo/labs";
import { Live } from "./demo/live";
import { Workspace } from "./demo/workspace";

// Only the hosted page names a feed. The offline build has no connection.
const feed = document.documentElement.dataset.feed;
const REPOSITORY = "https://github.com/jiminRolandSong/DIP";

type Page = {
  id: string;
  title: string;
  icon: Parameters<typeof Icon>[0]["name"];
  kind: string;
  view: ReactNode;
};
const groups: [string, Page[]][] = [
  [
    "Investigate",
    [
      {
        id: "incidents",
        title: "Incidents",
        icon: "scan",
        kind: "Fixed example",
        view: <Incidents />,
      },
      {
        id: "index",
        title: "Index lab",
        icon: "db",
        kind: "Recorded lab run",
        view: <IndexLab />,
      },
      {
        id: "forecast",
        title: "Forecast",
        icon: "spark",
        kind: "Fixed example",
        view: <Forecast />,
      },
    ],
  ],
  [
    "Operate",
    [
      {
        id: "workspace",
        title: "Workspace",
        icon: "bars",
        kind: "Simulation",
        view: <Workspace />,
      },
      {
        id: "access",
        title: "Access",
        icon: "lock",
        kind: "Simulation",
        view: <AccessDemo />,
      },
      {
        id: "agents",
        title: "Agent outage",
        icon: "clock",
        kind: "Simulation",
        view: <AgentReplay />,
      },
    ],
  ],
  [
    "Measure",
    [
      {
        id: "benchmarks",
        title: "Benchmarks",
        icon: "bars",
        kind: "Recorded lab run",
        view: <Benchmarks />,
      },
    ],
  ],
];
if (feed)
  groups.unshift([
    "Now",
    [
      {
        id: "live",
        title: "Live",
        icon: "pulse",
        kind: "",
        view: <Live feed={feed} />,
      },
    ],
  ]);
const pages = groups.flatMap(([, items]) => items);
const selected = () =>
  pages.find(({ id }) => location.hash === "#" + id) ?? pages[0];

function Site() {
  const [page, change] = useState(selected);
  const [light, toggle] = useState(false);
  useEffect(() => {
    const route = () => {
      change(selected());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  return (
    <div className="site">
      <div className="rail">
        <a className="mark" href={"#" + pages[0].id} aria-label="DIP home">
          <svg width="30" height="32" viewBox="0 0 34 36" aria-hidden="true">
            <path className="low" d="m1 21 16 8 16-8v6l-16 8-16-8z" />
            <path className="mid" d="m1 12 16 8 16-8v6l-16 8-16-8z" />
            <path className="top" d="M1 8 17 0l16 8-16 9z" />
          </svg>
          <strong>DIP</strong>
        </a>
        <nav aria-label="Pages">
          {groups.map(([name, items]) => (
            <div key={name}>
              <span>{name}</span>
              {items.map(({ id, title, icon }) => (
                <a
                  key={id}
                  href={"#" + id}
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
            onClick={() => {
              document.documentElement.classList.toggle("light", !light);
              toggle(!light);
            }}
          >
            <Icon name={light ? "moon" : "sun"} />
          </button>
          <a href={REPOSITORY}>GitHub ↗</a>
        </div>
      </div>
      <main className="demo">
        {page.kind && <p className="kind">{page.kind}</p>}
        {page.view}
        <footer>
          <p>
            {page.id === "live"
              ? "One agent watches one synthetic PostgreSQL database. Every number comes from a sample that DIP accepted. History resets when the gateway restarts."
              : "This page makes no database connection. Optional AI runs in your browser."}
          </p>
          <span>DIP 2.0</span>
        </footer>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<Site />);
