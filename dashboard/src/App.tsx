import { useEffect, useRef, type ReactElement } from "react";

import { usePolled } from "./usePolled";
import { fetchPlatformHealth } from "./health";
import { Kiosk } from "./Kiosk";
import { AreasView } from "./Areas";
import { ChangesView } from "./Changes";
import { ImageryView } from "./Imagery";
import { Nav } from "./Nav";
import { DataView } from "./Data";
import { OwnerView } from "./Owner";
import { PlanView } from "./Plan";
import { ReportsView } from "./Reports";
import { ResultsView } from "./Results";
import { Live } from "./Live";
import type { Route } from "./route";
import { ScheduleView } from "./ScheduleTimeline";
import { StationDetail } from "./StationDetail";
import { StationList } from "./StationList";
import { snapshotClass } from "./snapshot";
import { SnapshotNote } from "./SnapshotNote";
import { StationMap } from "./StationMap";
import { useRoute } from "./useRoute";
import { useStations } from "./useStations";
import { WaysIn } from "./WaysIn";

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

function Stations({ selectedId, go }: { selectedId: string | null; go: (route: Route) => void }) {
  const { stations, fetchedAt, snapshot, error } = useStations();
  const select = (stationId: string | null) => {
    go({ view: "stations", stationId });
  };
  const selected = stations?.find((station) => station.stationId === selectedId) ?? null;
  return (
    <>
      <section aria-labelledby="stations-heading" className={snapshotClass("", snapshot)}>
        <h2 id="stations-heading">Stations</h2>
        <SnapshotNote snapshot={snapshot} what="The station list and map show">
          {" "}
          Liveness and heartbeat ages are as of then.
        </SnapshotNote>
        {error !== null && (
          <p role="alert">
            The station directory could not be refreshed: {error}
            {fetchedAt !== null && ` Showing the list as of ${fetchedAt.toLocaleTimeString()}.`}
          </p>
        )}
        {stations === null || fetchedAt === null ? (
          error === null && <p className="dim">Loading the station directory…</p>
        ) : (
          <>
            <StationMap stations={stations} onSelect={select} />
            <StationList
              stations={stations}
              now={fetchedAt}
              selectedId={selectedId}
              onSelect={select}
            />
          </>
        )}
      </section>
      <StationDetail
        station={selected}
        onClear={() => {
          select(null);
        }}
      />
    </>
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
  return VIEWS[route.view](route, go);
}

export function App() {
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
        <Kiosk go={go} />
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
        <PlatformStatus />
      </header>
      <Nav route={route} />
      <main id="content" ref={content} tabIndex={-1}>
        <View route={route} go={go} />
        <WaysIn />
      </main>
    </div>
  );
}
