// Stations as map features (D-408): a point where the API publishes each one,
// and a ring as wide as that position's precision (D-082).
//
// The position is the public one, already coarsened by the API; nothing here
// sharpens it. Simulated stations carry `simulated` into every feature, so the
// style can draw them hollow, as the list does, and the tooltip says so in
// words (rule 5).

import type { Feature, FeatureCollection, Point, Polygon } from "geojson";

import type { Station } from "../stations";
import { circle, precisionRadiusKm } from "./geometry";

export interface StationProperties {
  stationId: string;
  name: string;
  simulated: boolean;
  liveness: Station["liveness"];
}

export function stationPoints(stations: Station[]): FeatureCollection<Point, StationProperties> {
  const features: Feature<Point, StationProperties>[] = stations.map((station) => ({
    type: "Feature",
    id: station.stationId,
    properties: {
      stationId: station.stationId,
      name: station.name,
      simulated: station.simulated,
      liveness: station.liveness,
    },
    geometry: { type: "Point", coordinates: [station.lonDeg, station.latDeg] },
  }));
  return { type: "FeatureCollection", features };
}

export function stationRings(stations: Station[]): FeatureCollection<Polygon, StationProperties> {
  const features: Feature<Polygon, StationProperties>[] = stations.map((station) => ({
    type: "Feature",
    properties: {
      stationId: station.stationId,
      name: station.name,
      simulated: station.simulated,
      liveness: station.liveness,
    },
    geometry: circle(station.lonDeg, station.latDeg, precisionRadiusKm(station.locationPrecisionDecimals)),
  }));
  return { type: "FeatureCollection", features };
}

/** West, south, east, north around every station, or null for none. */
export function stationBounds(stations: Station[]): [number, number, number, number] | null {
  if (stations.length === 0) {
    return null;
  }
  const lons = stations.map((one) => one.lonDeg);
  const lats = stations.map((one) => one.latDeg);
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)];
}

/**
 * Where a globe should face: a physical station if there is one, since it is
 * the one a reader comes to see, and otherwise the middle of the fleet.
 */
export function stationsFacing(stations: Station[]): [number, number] {
  const physical = stations.find((one) => !one.simulated);
  if (physical !== undefined) {
    return [physical.lonDeg, physical.latDeg];
  }
  const [west, south, east, north] = stationBounds(stations) ?? [0, 0, 0, 0];
  return [(west + east) / 2, (south + north) / 2];
}
