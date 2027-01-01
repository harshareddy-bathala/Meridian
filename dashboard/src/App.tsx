import { lazy, Suspense, useEffect, useRef, type ReactElement } from "react";

import { usePolled } from "./usePolled";
import { fetchPlatformHealth } from "./health";
import { Nav } from "./Nav";
import type { Route } from "./route";
import { SatelliteNamesProvider } from "./SatelliteName";
import { ThemeToggle } from "./ThemeToggle";
import { useRoute } from "./useRoute";
import { ViewBoundary } from "./ViewBoundary";
import { WaysIn } from "./WaysIn";

// Each view is its own download, so a reader of one page does not fetch the
// maps and tables of the other eleven.
const Live = lazy(async () => ({ default: (await import("./Live")).Live }));
const Stations = lazy(async () => ({ default: (await import("./Stations")).Stations }));
const ScheduleView = lazy(async () => ({ default: (await import("./ScheduleTimeline")).ScheduleView }));
const ResultsView = lazy(async () => ({ default: (await import("./Results")).ResultsView }));
const AreasView = lazy(async () => ({ default: (await import("./Areas")).AreasView }));
const ImageryView = lazy(async () => ({ default: (await import("./Imagery")).ImageryView }));
const ChangesView = lazy(async () => ({ default: (await import("./Changes")).ChangesView }));
const ReportsView = lazy(async () => ({ default: (await import("./Reports")).ReportsView }));
const DataView = lazy(async () => ({ default: (await import("./Data")).DataView }));
const PlanView = lazy(async () => ({ default: (await import("./Plan")).PlanView }));
const OwnerView = lazy(async () => ({ default: (await import("./Owner")).OwnerView }));
const Kiosk = lazy(async () => ({ default: (await import("./Kiosk")).Kiosk }));

function PlatformStatus() {
  const { value, error, snapshot } = usePolled("health", fetchPlatformHealth);
  if (error !== null || snapshot !== null) {
    return <p role="alert">Platform status unknown · {error ?? "Snapshot only"}</p>;
  }
  if (!value) return <p className="dim">Contacting the platform…</p>;
  return (
    <p className="status">
      <span className={value.status === "ok" ? "liveness liveness-online" : "badge-warning"}>
        Platform {value.status}
      </span>
      <span>Database {value.database}</span>
      <span>v{value.version}</span>
    </p>
  );
}

type Go = (route: Route) => void;

const VIEWS: Record<Route["view"], (route: Route, go: Go) => ReactElement> = {
  live: (_, go) => <Live go={go} />,
  stations: (route, go) => <Stations selectedId={route.stationId} go={go} />,
  schedule: (route, go) => <ScheduleView stationId={route.stationId} go={go} />,
  results: (_, go) => <ResultsView go={go} />,
  areas: (route, go) => <AreasView areaId={route.areaId ?? null} go={go} />,
  imagery: (route, go) => <ImageryView hash={route.sceneHash ?? null} go={go} />,
  changes: (_, go) => <ChangesView go={go} />,
  reports: () => <ReportsView />,
  data: () => <DataView />,
  plan: () => <PlanView />,
  owner: () => <OwnerView />,
  kiosk: (_, go) => <Kiosk go={go} />,
};

function View({ route, go }: { route: Route; go: Go }) {
  return (
    <ViewBoundary key={route.view}>
      <Suspense fallback={<p className="dim">Loading this page…</p>}>{VIEWS[route.view](route, go)}</Suspense>
    </ViewBoundary>
  );
}

function Shell() {
  const [route, go] = useRoute();
  const content = useRef<HTMLElement>(null);
  const previous = useRef(route.view);
  useEffect(() => {
    if (previous.current !== route.view) {
      previous.current = route.view;
      content.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }, [route.view]);

  if (route.view === "kiosk") {
    return (
      <main className="kiosk-main" tabIndex={-1} ref={content}>
        <a href="#/live">Exit kiosk</a>
        <h1 className="visually-hidden">Meridian</h1>
        <View route={route} go={go} />
      </main>
    );
  }
  return (
    <div className="dashboard">
      <a className="skip" href="#content" onClick={(event) => {
        // The hash belongs to the router. Keep deep links intact when skipping.
        event.preventDefault();
        content.current?.focus();
        content.current?.scrollIntoView();
      }}>Skip to content</a>
      <header className="masthead">
        <h1>
          <svg aria-hidden="true" viewBox="0 0 48 48" width="32" height="32" fill="none" stroke="currentColor" strokeWidth="3">
            <circle cx="24" cy="24" r="21" />
            <path d="M24 3a10 21 0 0 0 0 42" />
          </svg>
          Meridian
        </h1>
        <div className="masthead-end">
          <PlatformStatus />
          <ThemeToggle />
        </div>
      </header>
      <Nav route={route} />
      <main id="content" ref={content} tabIndex={-1}>
        <View route={route} go={go} />
        <WaysIn />
      </main>
    </div>
  );
}

export function App() {
  return (
    <SatelliteNamesProvider>
      <Shell />
    </SatelliteNamesProvider>
  );
}
