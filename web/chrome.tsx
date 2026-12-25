import { useState } from "react";
const icons = {
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  bars: "M4 20V9m6 11V4m6 16v-7m5 7V7",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4",
  moon: "M20 16A9 9 0 0 1 8 3a9.5 9.5 0 1 0 12 13Z",
  scan: "M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5m4-4h3l2-4 2 8 2-4h2",
  spark: "M10 3Q10 12 2 13Q10 13 10 22Q11 13 19 13Q11 12 10 3ZM19 2v6m-3-3h6",
  check: "M3 12l6 6L21 6",
  plus: "M12 5v14M5 12h14",
  search: "M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0M15.5 15.5 21 21",
  db: "M4 6a8 3 0 1 1 16 0 8 3 0 1 1-16 0v12a8 3 0 0 0 16 0V6m-16 6a8 3 0 0 0 16 0",
};
export function Icon({ name }: { name: keyof typeof icons }) {
  return (
    <svg
      className="icon"
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={icons[name]} />
    </svg>
  );
}
export function Header({
  demo = false,
  hosted = false,
}: {
  demo?: boolean;
  hosted?: boolean;
}) {
  const [light, toggle] = useState(false);
  return (
    <header>
      <div className="line">
        <div className="brand">
          <svg width="34" height="36" viewBox="0 0 34 36" aria-hidden="true">
            <path fill="#33a995" d="m1 21 16 8 16-8v6l-16 8-16-8z" />
            <path fill="#47d9b7" d="m1 12 16 8 16-8v6l-16 8-16-8z" />
            <path fill="#7ffadd" d="M1 8 17 0l16 8-16 9z" />
          </svg>
          DIP<span>Database Intelligence</span>
        </div>
        <div className="tools">
          <span className="tag">
            {demo ? "Offline demo" : hosted ? "Private" : "Local workspace"}
          </span>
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
          {hosted && (
            <form action="/logout" method="post">
              <button>Sign out</button>
            </form>
          )}
          {demo && (
            <a
              href="https://github.com/jiminRolandSong/DIP"
              aria-label="GitHub repository"
            >
              <svg
                width="21"
                height="21"
                viewBox="0 0 24 24"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M12 1a11 11 0 0 0-3.5 21.4c.6.1.8-.3.8-.6v-2c-3.3.7-4-1.4-4-1.4-.5-1.3-1.2-1.7-1.2-1.7-1-.7.1-.7.1-.7 1.1.1 1.7 1.2 1.7 1.2 1 1.8 2.7 1.3 3.4 1a2 2 0 0 1 .7-1.5c-2.6-.3-5.4-1.3-5.4-5.8 0-1.3.5-2.4 1.2-3.2-.1-.3-.5-1.6.2-3.1 0 0 1-.3 3.3 1.2a12 12 0 0 1 5.9 0c2.3-1.5 3.3-1.2 3.3-1.2.7 1.5.3 2.8.1 3.1.8.8 1.2 1.9 1.2 3.2 0 4.5-2.7 5.5-5.4 5.8.5.4.8 1.1.8 2.1v3c0 .3.2.7.8.6A11 11 0 0 0 12 1Z" />
              </svg>
            </a>
          )}
        </div>
      </div>
    </header>
  );
}
