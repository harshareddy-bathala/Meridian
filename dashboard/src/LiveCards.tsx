// The cards beside the globe (D-409): the passes now and next, the stations,
// and the orbits every position is predicted from. Presentational: the view
// hands each one its data, and each says when that data was read.
//
// A card's dot keeps the map's meanings: green is a link, amber is predicted.
// Its words say the same without the colour.

import type { ReactNode } from "react";

import { Fleet } from "./Fleet";
import { formatAge, formatCountdown } from "./format";
import { SatelliteName } from "./SatelliteName";
import { nextPass, passesUnderWay, type Assignment } from "./schedule";
import { SimBadge } from "./SimBadge";
import type { Station } from "./stations";
import { STALE_ORBIT_DAYS } from "./stationSchedule";
import { describeOmission, describeOrbitAge, type SatelliteTracks } from "./tracks";

/** Passes under way listed by name; the rest are counted. */
const SHOWN_UNDER_WAY = 3;

interface CardProps {
  id: string;
  title: ReactNode;
  dot?: "signal" | "trace" | "ink";
  /** When what the card shows was read, or null before it has been. */
  readAt: Date | null;
  now: Date;
  children: ReactNode;
}

export function Card({ id, title, dot = "ink", readAt, now, children }: CardProps) {
  return (
    <section className="now-card" aria-labelledby={id}>
      <h3 id={id}>
        <span className={`dot dot-${dot}`} aria-hidden="true" />
        {title}
      </h3>
      {children}
      {readAt !== null && <p className="card-age">Read {formatAge(readAt.toISOString(), now)}</p>}
    </section>
  );
}

export interface PassesProps {
  /** The network's passes, or null while they load or cannot be trusted. */
  passes: Assignment[] | null;
  /** Why the passes are not shown, when they are not. */
  note: string | null;
  readAt: Date | null;
  now: Date;
  /** A station's name by its id, so a pass names the station a reader knows. */
  names: Map<string, string>;
}

function PassLine({ pass, names, when }: { pass: Assignment; names: Map<string, string>; when: string }) {
  return (
    <p className="now-pass">
      <span className="sat">
        <SatelliteName id={pass.satelliteId} />
      </span>
      <span className="where">
        over {names.get(pass.stationId) ?? pass.stationId} {pass.simulated && <SimBadge />}
      </span>
      <strong className="when">{when}</strong>
    </p>
  );
}

function UnderWay({ passes, nowMs, names }: { passes: Assignment[]; nowMs: number; names: Map<string, string> }) {
  const under = passesUnderWay(passes, nowMs);
  const more = under.length - SHOWN_UNDER_WAY;
  if (under.length === 0) {
    return <p className="dim">No scheduled pass is under way.</p>;
  }
  return (
    <>
      {under.slice(0, SHOWN_UNDER_WAY).map((one) => (
        <PassLine
          key={one.assignmentId}
          pass={one}
          names={names}
          when={`Ends ${formatCountdown(Date.parse(one.endAt) - nowMs)}`}
        />
      ))}
      {more > 0 && (
        <p className="more">
          and {more} more {more === 1 ? "pass" : "passes"} under way
        </p>
      )}
    </>
  );
}

export function PassNow({ passes, note, readAt, now, names }: PassesProps) {
  return (
    <Card id="pass-now" title="Pass under way" dot="signal" readAt={passes === null ? null : readAt} now={now}>
      {passes === null ? <p className="dim">{note}</p> : <UnderWay passes={passes} nowMs={now.getTime()} names={names} />}
    </Card>
  );
}

export function PassNext({ passes, note, readAt, now, names }: PassesProps) {
  const nowMs = now.getTime();
  const next = passes === null ? null : nextPass(passes, nowMs);
  return (
    <Card id="pass-next" title="Next pass" dot="trace" readAt={passes === null ? null : readAt} now={now}>
      {next === null ? (
        <p className="dim">{passes === null ? note : "No later pass is scheduled yet."}</p>
      ) : (
        <PassLine pass={next} names={names} when={`Starts ${formatCountdown(Date.parse(next.startAt) - nowMs)}`} />
      )}
    </Card>
  );
}

export function StationsCard({ stations, readAt, now }: { stations: Station[] | null; readAt: Date | null; now: Date }) {
  return (
    <Card id="stations-card" title={<a href="#/stations">Stations</a>} readAt={readAt} now={now}>
      {stations === null ? <p className="dim">Loading the station directory…</p> : <Fleet stations={stations} />}
    </Card>
  );
}

export function Orbits({ tracks }: { tracks: SatelliteTracks }) {
  if (tracks.satellites.length === 0 && tracks.omitted.length === 0) {
    return <p className="dim">No satellite is tracked yet.</p>;
  }
  return (
    <ul className="orbit-list">
      {tracks.satellites.map((one) => (
        <li key={one.satelliteId}>
          <strong>{one.name}</strong> {describeOrbitAge(one.elementSetAgeS, STALE_ORBIT_DAYS)}
          {!one.isActive && ", believed silent"}
        </li>
      ))}
      {tracks.omitted.map((one) => (
        <li key={one.satelliteId}>{describeOmission(one)}</li>
      ))}
    </ul>
  );
}

export function OrbitsCard({ tracks, readAt, now }: { tracks: SatelliteTracks | null; readAt: Date | null; now: Date }) {
  return (
    <Card id="orbits-card" title="Orbits" dot="trace" readAt={readAt} now={now}>
      {tracks === null ? <p className="dim">Loading the orbits…</p> : <Orbits tracks={tracks} />}
    </Card>
  );
}
