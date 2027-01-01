// The top of the Live view (D-409), laid out as the site lays out a page: the
// title, one sentence that says where things stand, then the globe beside the
// passes now and next and the stations they are over.

import { formatUtcClock } from "./format";
import { LiveBadge } from "./LiveBadge";
import { PassNext, PassNow, StationsCard, type PassesProps } from "./LiveCards";
import { MeridianMap } from "./map/MeridianMap";
import { skyTime, type SkyData } from "./map/skyFeatures";
import { hasWebGL } from "./map/webgl";
import { passesUnderWay, type Assignment } from "./schedule";
import { simulatedShare } from "./Fleet";
import { SkyTable } from "./SkyTable";
import type { Snapshot } from "./snapshot";
import type { Station } from "./stations";
import { expiredAt } from "./tracks";

export interface StageProps {
  stations: Station[] | null;
  stationsReadAt: Date | null;
  /** How many satellites are tracked, or null while the tracks load. */
  satellites: number | null;
  passes: Omit<PassesProps, "now">;
  sky: SkyData;
  now: Date;
  snapshot: Snapshot | null;
  onSelect: (stationId: string) => void;
  /** Whether the globe turns by itself: the kiosk's, while nobody touches it. */
  turning: boolean;
}

function count(n: number, one: string, many: string): string {
  return `${String(n)} ${n === 1 ? one : many}`;
}

/** What is being received, in the words of a prediction: nothing here has been decoded yet. */
function receiving(passes: Assignment[], nowMs: number): string {
  const under = passesUnderWay(passes, nowMs).length;
  return under === 0
    ? " No scheduled pass is under way."
    : ` ${count(under, "scheduled pass is", "scheduled passes are")} under way.`;
}

/** One sentence: what is tracked, over what, and which passes are on. */
export function liveLede(
  stations: Station[],
  satellites: number | null,
  passes: Assignment[] | null,
  nowMs: number,
): string {
  const simulated = stations.filter((one) => one.simulated).length;
  const share = simulated === 0 ? "" : `, ${simulatedShare(simulated, stations.length)}`;
  const fleet = `${count(stations.length, "station", "stations")}${share}`;
  const tracked = satellites === null ? `${fleet}.` : `${count(satellites, "satellite", "satellites")} tracked over ${fleet}.`;
  return passes === null ? tracked : tracked + receiving(passes, nowMs);
}

function Clock({ now, snapshot }: { now: Date; snapshot: Snapshot | null }) {
  if (snapshot !== null && snapshot.takenAt === null) {
    return null;
  }
  const at = snapshot?.takenAt ?? now;
  return (
    <p className="utc">
      {snapshot === null ? "Now" : "As of"}
      <time dateTime={at.toISOString()}>{formatUtcClock(at)}</time>
    </p>
  );
}

function Head({ stations, satellites, passes, now, snapshot }: StageProps) {
  return (
    <header className="view-head">
      <div>
        <p className="eyebrow">
          {snapshot === null ? "The network, now" : "The network, when last heard"} <LiveBadge snapshot={snapshot} />
        </p>
        <h2 id="live-heading" className="view-title">
          Live
        </h2>
        {stations !== null && (
          <p className="view-lede">{liveLede(stations, satellites, passes.passes, now.getTime())}</p>
        )}
      </div>
      <Clock now={now} snapshot={snapshot} />
    </header>
  );
}

/** Said beside the globe, where a satellite stands still because its track has run out. */
export function expiredNote(sky: SkyData, nowMs: number): string | undefined {
  const names = sky.tracks.filter((one) => expiredAt(one.track, nowMs) !== null).map((one) => one.name);
  return names.length === 0
    ? undefined
    : `Track expired: ${names.join(", ")}. Each is shown where it was last predicted to be.`;
}

export function LiveStage(props: StageProps) {
  const { stations, sky, now, passes } = props;
  return (
    <>
      <Head {...props} />
      <div className="live-grid">
        {stations !== null && (
          <div>
            <MeridianMap
              stations={stations}
              onSelect={props.onSelect}
              label="Globe of stations and satellites"
              initialProjection="globe"
              sky={sky}
              turning={props.turning}
              caption={expiredNote(sky, skyTime(sky))}
            />
            <SkyTable sky={sky} nowMs={skyTime(sky)} stations={stations} names={passes.names} open={!hasWebGL()} />
          </div>
        )}
        <div className="now-rail">
          <PassNow {...passes} now={now} />
          <PassNext {...passes} now={now} />
          <StationsCard stations={stations} readAt={props.stationsReadAt} now={now} />
        </div>
      </div>
    </>
  );
}
