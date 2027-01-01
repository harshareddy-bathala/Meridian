import { useMemo } from "react";

import { fetchAggregates } from "./aggregates";
import { ConditionsCard } from "./Conditions";
import { fetchConditions } from "./conditions";
import { fetchEvents } from "./events";
import { Feed } from "./Feed";
import { formatDay, formatFrequency } from "./format";
import { OrbitsCard } from "./LiveCards";
import { TodayFigures, Week } from "./LiveFigures";
import { LiveStage } from "./LiveStage";
import type { SkyData } from "./map/skyFeatures";
import { fetchOpenWarnings, type NetworkWarning } from "./networkWarnings";
import { REFRESH_MS } from "./refresh";
import type { Route } from "./route";
import { fetchNetworkPasses } from "./schedule";
import { SimBadge } from "./SimBadge";
import { SnapshotNote } from "./SnapshotNote";
import { oldest, snapshotClass, type Snapshot } from "./snapshot";
import { fetchTracks } from "./tracks";
import { useNow } from "./useNow";
import { usePolled } from "./usePolled";
import { useStations } from "./useStations";

// What is happening now, for a reader who owns no station: the time, what is
// overhead and where every satellite goes next, the next pass, today's passes
// and the week's, the stations and the orbits they are scheduled from, the
// conditions outside (the geomagnetic index and the cloud), and what just
// happened. No images (Stage 37). Every settled pass, and the thirty days'
// figures, are the results page's (D-365).
// Measured and simulated figures are stated apart, each simulated one marked
// (rule 5), and every absence is a sentence (D-086).

/** Tracks are sampled once a minute on the platform (D-361). */
const TRACKS_REFRESH_MS = 60_000;

type Go = (route: Route) => void;

export function Warnings({ warnings, go }: { warnings: NetworkWarning[]; go: Go }) {
  if (warnings.length === 0) {
    return <p className="dim">No receive-chain warning is open.</p>;
  }
  return (
    <ul className="warnings">
      {warnings.map((one) => (
        <li key={one.warningId}>
          <span className="badge badge-warning">Warning</span>{" "}
          <button
            type="button"
            className="link mono"
            onClick={() => {
              go({ view: "stations", stationId: one.stationId });
            }}
          >
            {one.stationId}
          </button>{" "}
          {one.band.toUpperCase()} {formatFrequency(one.freqMinHz)}: {one.shortfallDb.toFixed(1)} dB short
          since {formatDay(one.raisedAt)} {one.simulated && <SimBadge />}
        </li>
      ))}
    </ul>
  );
}

function useLive() {
  const reads = {
    directory: useStations(),
    tracks: usePolled("tracks", fetchTracks, TRACKS_REFRESH_MS, ["tracks"]),
    passes: usePolled("network-passes", fetchNetworkPasses, REFRESH_MS, ["passes"]),
    aggregates: usePolled("aggregates", fetchAggregates, REFRESH_MS, ["passes"]),
    events: usePolled("events", fetchEvents, REFRESH_MS, ["events"]),
    conditions: usePolled("conditions", fetchConditions, REFRESH_MS, ["conditions"]),
    warnings: usePolled("open-warnings", fetchOpenWarnings, REFRESH_MS, ["warnings"]),
  };
  const all = Object.values(reads);
  const snapshot = all.reduce<Snapshot | null>((held, one) => oldest(held, one.snapshot), null);
  const errors = all.map((one) => one.error).filter((one) => one !== null);
  const names = new Map((reads.directory.stations ?? []).map((one) => [one.stationId, one.name]));
  return { ...reads, snapshot, errors, names };
}

type LiveReads = ReturnType<typeof useLive>;

/**
 * What the map draws. Held at the moment the tracks are from when a refresh
 * failed or the front served a kept copy: a satellite is never drawn where an
 * old track only guesses it is. A copy that does not say when it is from draws
 * no satellite at all.
 */
function useSky(live: LiveReads): SkyData {
  const { tracks, passes, conditions } = live;
  const isHeld = tracks.snapshot !== null || tracks.error !== null;
  const heldAtMs = isHeld ? (tracks.fetchedAt?.getTime() ?? null) : null;
  return useMemo(
    () => ({
      tracks: isHeld && heldAtMs === null ? [] : (tracks.value?.satellites ?? []),
      passes: passes.value ?? [],
      sun: conditions.value?.sun ?? null,
      heldAtMs,
    }),
    [tracks.value, passes.value, conditions.value, isHeld, heldAtMs],
  );
}

/** Why no pass is named: a kept copy or a failed read cannot say what is under way now. */
function passesNote(live: LiveReads): string | null {
  if (live.passes.error !== null || live.snapshot !== null) {
    return "Current and next passes are unavailable until live updates resume.";
  }
  return live.passes.value === null ? "Loading the schedule…" : null;
}

function NowSection({ live, now, go, turning }: { live: LiveReads; now: Date; go: Go; turning: boolean }) {
  const { directory, tracks, conditions } = live;
  const note = passesNote(live);
  return (
    <>
      <LiveStage
        stations={directory.stations}
        stationsReadAt={directory.fetchedAt}
        satellites={tracks.value?.satellites.length ?? null}
        passes={{
          passes: note === null ? live.passes.value : null,
          note,
          readAt: live.passes.fetchedAt,
          names: live.names,
        }}
        sky={useSky(live)}
        now={now}
        snapshot={live.snapshot}
        onSelect={(stationId) => {
          go({ view: "stations", stationId });
        }}
        turning={turning}
      />
      <div className="live-below">
        <OrbitsCard tracks={tracks.value} readAt={tracks.fetchedAt} now={now} />
        <ConditionsCard conditions={conditions.value} readAt={conditions.fetchedAt} now={now} />
      </div>
    </>
  );
}

function FiguresSection({ live }: { live: LiveReads }) {
  const aggregates = live.aggregates.value;
  if (aggregates === null) {
    return <p className="dim">Loading the network&apos;s figures…</p>;
  }
  return (
    <>
      <h3>Today</h3>
      <div className="figures">
        <TodayFigures population={aggregates.measured} marginS={aggregates.settleMarginS} />
        <TodayFigures population={aggregates.simulated} marginS={aggregates.settleMarginS} />
      </div>
      <h3>This week</h3>
      <div className="figures">
        <Week population={aggregates.measured} />
        <Week population={aggregates.simulated} />
      </div>
    </>
  );
}

export function Live({ go, turning = false }: { go: Go; turning?: boolean }) {
  const live = useLive();
  const now = useNow(1000);
  return (
    <section aria-labelledby="live-heading" className={snapshotClass("view", live.snapshot)}>
      <SnapshotNote snapshot={live.snapshot} what="This view shows" />
      {live.errors.map((one) => (
        <p role="alert" key={one}>
          {one}
        </p>
      ))}
      <NowSection live={live} now={now} go={go} turning={turning} />
      <FiguresSection live={live} />
      <h3>What just happened</h3>
      {live.events.value !== null && <Feed events={live.events.value} names={live.names} go={go} />}
      <h3>Receive-chain warnings</h3>
      {live.warnings.value !== null && <Warnings warnings={live.warnings.value} go={go} />}
      <p className="dim">
        Every settled pass, and the thirty days&apos; capture rate and loss budget, are on{" "}
        <a href="#/results">Results</a>.
      </p>
    </section>
  );
}
