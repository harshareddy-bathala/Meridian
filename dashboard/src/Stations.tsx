// The stations page: every station on a map and in a list, and the one chosen.

import type { Route } from "./route";
import { snapshotClass } from "./snapshot";
import { SnapshotNote } from "./SnapshotNote";
import { StationDetail } from "./StationDetail";
import { StationList } from "./StationList";
import { StationMap } from "./StationMap";
import { useStations } from "./useStations";

export function Stations({ selectedId, go }: { selectedId: string | null; go: (route: Route) => void }) {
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
