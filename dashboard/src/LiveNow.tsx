// The live page's first screen: the time, what is overhead, the next pass, and
// the orbits it is all predicted from. Presentational: the view hands each one
// its data.

import { formatCountdown, formatUtcClock } from "./format";
import { SatelliteName } from "./SatelliteName";
import { nextPass, passesUnderWay, type Assignment } from "./schedule";
import { SimBadge } from "./SimBadge";
import { STALE_ORBIT_DAYS } from "./stationSchedule";
import { describeOmission, describeOrbitAge, type SatelliteTracks } from "./tracks";

export function Clock({ now }: { now: Date }) {
  return (
    <p className="clock">
      <time dateTime={now.toISOString()}>{formatUtcClock(now)}</time>
    </p>
  );
}

interface PassesProps {
  passes: Assignment[];
  now: Date;
  /** A station's name by its id, so a pass names the station a reader knows. */
  names: Map<string, string>;
}

function stationName(names: Map<string, string>, stationId: string): string {
  return names.get(stationId) ?? stationId;
}

export function Overhead({ passes, now, names }: PassesProps) {
  const nowMs = now.getTime();
  const under = passesUnderWay(passes, nowMs);
  const next = nextPass(passes, nowMs);
  return (
    <div className="overhead">
      <div>
        <p className="pass-label">In progress</p>
        {under.length === 0 ? (
          <p>No scheduled pass is under way.</p>
        ) : (
          <ul className="under-way" aria-label="Passes in progress" tabIndex={0}>
            {under.map((one) => (
              <li key={one.assignmentId}>
                <SatelliteName id={one.satelliteId} /> over {stationName(names, one.stationId)}{" "}
                {one.simulated && <SimBadge />}
                <strong className="countdown">Ends {formatCountdown(Date.parse(one.endAt) - nowMs)}</strong>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <p className="pass-label">Next pass</p>
        {next === null ? (
          <p className="dim">No later pass is scheduled yet.</p>
        ) : (
          <p>
            <SatelliteName id={next.satelliteId} /> over {stationName(names, next.stationId)}{" "}
            {next.simulated && <SimBadge />}
            <strong className="countdown">Starts {formatCountdown(Date.parse(next.startAt) - nowMs)}</strong>
          </p>
        )}
      </div>
    </div>
  );
}

export function Orbits({ tracks }: { tracks: SatelliteTracks }) {
  if (tracks.satellites.length === 0 && tracks.omitted.length === 0) {
    return <p className="dim">No satellite is tracked yet.</p>;
  }
  return (
    <ul className="orbits">
      {tracks.satellites.map((one) => (
        <li key={one.satelliteId}>
          {one.name}: {describeOrbitAge(one.elementSetAgeS, STALE_ORBIT_DAYS)}
          {!one.isActive && ", believed silent"}
        </li>
      ))}
      {tracks.omitted.map((one) => (
        <li key={one.satelliteId} className="dim">
          {describeOmission(one)}
        </li>
      ))}
    </ul>
  );
}
