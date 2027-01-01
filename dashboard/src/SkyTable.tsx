// The globe in words (D-409): where each satellite is, and every station, for a
// reader who cannot see the map, cannot point at it, or whose browser cannot
// draw it, when it opens by itself. Made from the same places the map draws, so
// the two cannot disagree.

import { formatDay, formatUtcClock, livenessLabel, precisionLabel } from "./format";
import { expiredAt, type SatelliteTrack } from "./tracks";
import { placeOf, type SkyData } from "./map/skyFeatures";
import { passesUnderWay } from "./schedule";
import { SimBadge } from "./SimBadge";
import type { Station } from "./stations";
import { TableScroll } from "./TableScroll";

/** "12° N, 78° E": to the degree, which is as fine as a position moving 7 km a second is read. */
export function describePlace(latDeg: number, lonDeg: number): string {
  const lat = Math.round(latDeg);
  const lon = Math.round(lonDeg);
  return `${String(Math.abs(lat))}° ${lat < 0 ? "S" : "N"}, ${String(Math.abs(lon))}° ${lon < 0 ? "W" : "E"}`;
}

function SatelliteRow({ one, nowMs, over }: { one: SatelliteTrack; nowMs: number; over: string[] }) {
  const at = placeOf(one, nowMs);
  const end = expiredAt(one.track, nowMs);
  return (
    <tr>
      <th scope="row">{one.name}</th>
      <td>{at === null ? "No position yet" : describePlace(at.place.latDeg, at.place.lonDeg)}</td>
      <td>{at === null ? "" : `${String(Math.round(at.place.altKm))} km`}</td>
      <td>
        {end === null
          ? over.length === 0
            ? "None"
            : over.join(", ")
          : `Track expired: last predicted for ${formatUtcClock(new Date(end))}`}
      </td>
    </tr>
  );
}

function Satellites({ sky, nowMs, names }: { sky: SkyData; nowMs: number; names: Map<string, string> }) {
  const under = passesUnderWay(sky.passes, nowMs);
  return (
    <TableScroll label="Satellites on the map">
      <table>
        <caption>Satellites, where they are predicted to be</caption>
        <thead>
          <tr>
            <th scope="col">Satellite</th>
            <th scope="col">Over</th>
            <th scope="col">Height</th>
            <th scope="col">Passes under way, predicted</th>
          </tr>
        </thead>
        <tbody>
          {sky.tracks.map((one) => (
            <SatelliteRow
              key={one.satelliteId}
              one={one}
              nowMs={nowMs}
              over={under
                .filter((pass) => pass.satelliteId === one.satelliteId)
                .map((pass) => `${names.get(pass.stationId) ?? pass.stationId}${pass.simulated ? " (simulated)" : ""}`)}
            />
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}

function StationsOnMap({ stations }: { stations: Station[] }) {
  return (
    <TableScroll label="Stations on the map">
      <table>
        <caption>Stations, where they are published</caption>
        <thead>
          <tr>
            <th scope="col">Station</th>
            <th scope="col">Status</th>
            <th scope="col">Location</th>
            <th scope="col">Joined</th>
          </tr>
        </thead>
        <tbody>
          {stations.map((one) => (
            <tr key={one.stationId}>
              <th scope="row">
                <a href={`#/stations/${encodeURIComponent(one.stationId)}`}>{one.name}</a>{" "}
                {one.simulated && <SimBadge />}
              </th>
              <td>{livenessLabel(one.liveness)}</td>
              <td>
                {describePlace(one.latDeg, one.lonDeg)}, published {precisionLabel(one.locationPrecisionDecimals)}
              </td>
              <td>{formatDay(one.registeredAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}

interface Props {
  sky: SkyData;
  nowMs: number;
  stations: Station[];
  names: Map<string, string>;
  /** Open from the start: when the browser cannot draw the map. */
  open: boolean;
}

export function SkyTable({ sky, nowMs, stations, names, open }: Props) {
  return (
    <details className="map-table" open={open}>
      <summary>The map as a table</summary>
      <Satellites sky={sky} nowMs={nowMs} names={names} />
      <StationsOnMap stations={stations} />
    </details>
  );
}
