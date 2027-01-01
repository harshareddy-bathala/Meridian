import { useRef, useState } from "react";
import type { Route, View } from "./route";

const GROUPS: { title: string; links: [View, string, string][] }[] = [
  { title: "Network", links: [
    ["live", "Live", "M2 12h5l3-8 4 16 3-8h5"],
    ["stations", "Stations", "M12 12v1m-5 8 5-9 5 9M8 8a6 6 0 0 0 0 8M16 8a6 6 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14"],
    ["schedule", "Schedule", "M3 5h18v16H3zM3 10h18M8 3v4m8-4v4M8 15h4"],
    ["results", "Results", "M3 3v18h18M8 17v-5m5 5V6m5 11V9"],
  ] },
  { title: "Earth", links: [
    ["areas", "Areas", "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15"],
    ["imagery", "Imagery", "M3 4h18v16H3zM3 17l5-5 4 4 4-6 5 6M8 8h1"],
    ["changes", "Changes", "M3 8h17l-4-4M21 16H4l4 4"],
  ] },
  { title: "Resources", links: [
    ["reports", "Reports", "M5 3h10l4 4v14H5zM9 9h3m-3 4h6m-6 4h6"],
    ["data", "Data", "M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0"],
    ["plan", "Plan", "M12 22S4 14 4 10a8 8 0 0 1 16 0c0 4-8 12-8 12ZM9 10a3 3 0 1 0 6 0 3 3 0 1 0-6 0"],
    ["owner", "Owners", "M8 7a4 4 0 1 0 8 0 4 4 0 1 0-8 0M4 21a8 7 0 0 1 16 0"],
    ["kiosk", "Kiosk", "M3 4h18v13H3zM12 17v4m-4 0h8"],
  ] },
];

export function Nav({ route }: { route: Route }) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  return (
    <nav aria-label="Views" onKeyDown={(event) => {
      if (open && event.key === "Escape") {
        setOpen(false);
        toggle.current?.focus();
      }
    }}>
      <button type="button" className="menu" ref={toggle} aria-controls="views" aria-expanded={open}
        onClick={() => { setOpen(!open); }}>
        {open ? "Close" : "Menu"}
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d={open ? "M5 5l14 14M5 19 19 5" : "M3 6h18M3 12h18M3 18h18"} />
        </svg>
      </button>
      <div id="views">
        {GROUPS.map(({ title, links }) => (
          <div key={title}>
            <p>{title}</p>
            <ul className="nav">
              {links.map(([view, label, path]) => (
                <li key={view}>
                  <a href={`#/${view}`} aria-current={route.view === view ? "page" : undefined}
                    onClick={(event) => {
                      if (!event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
                        setOpen(false);
                        document.querySelector("main")?.focus({ preventScroll: true });
                      }
                    }}>
                    <svg aria-hidden="true" viewBox="0 0 24 24"><path d={path} /></svg>
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  );
}
