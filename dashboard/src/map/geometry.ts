// Pure geometry for the map (D-408): no MapLibre and no browser, so it is
// tested on its own.
//
// Only shapes the dashboard draws around what the API already published: a
// ring for how coarsely a station's position is published, and the graticule
// as GeoJSON. Nothing here propagates an orbit (ARCHITECTURE.md rule 2).

import type { Feature, FeatureCollection, LineString, Polygon } from "geojson";

import { graticule } from "../graticule";

/** Metres in a degree of latitude, the figure `precisionLabel` uses. */
const METRES_PER_DEGREE = 111_320;

/** The mean Earth radius, in km, for a ring's small-circle arithmetic. */
const EARTH_RADIUS_KM = 6371.0088;

const RAD = Math.PI / 180;

/**
 * How far the real position can be from a published one, in km.
 *
 * A coordinate published to `decimals` places is off by at most half a unit in
 * each axis, so the true point lies within half the cell's diagonal. At the
 * equator that is the largest it gets; the ring is drawn at that size
 * everywhere, so it always contains the station (D-082).
 */
export function precisionRadiusKm(decimals: number): number {
  const cellKm = METRES_PER_DEGREE / 10 ** decimals / 1000;
  return (cellKm / 2) * Math.SQRT2;
}

/** The point `distanceKm` from `[lon, lat]` on `bearingDeg`, on a sphere. */
function destination(lonDeg: number, latDeg: number, distanceKm: number, bearingDeg: number): [number, number] {
  const angular = distanceKm / EARTH_RADIUS_KM;
  const lat1 = latDeg * RAD;
  const lon1 = lonDeg * RAD;
  const bearing = bearingDeg * RAD;
  const lat2 = Math.asin(
    Math.sin(lat1) * Math.cos(angular) + Math.cos(lat1) * Math.sin(angular) * Math.cos(bearing),
  );
  const lon2 =
    lon1 +
    Math.atan2(
      Math.sin(bearing) * Math.sin(angular) * Math.cos(lat1),
      Math.cos(angular) - Math.sin(lat1) * Math.sin(lat2),
    );
  // Normalised to [-180, 180) so a ring near the antimeridian stays one ring.
  const lon = ((((lon2 / RAD + 180) % 360) + 360) % 360) - 180;
  return [lon, lat2 / RAD];
}

/** A closed ring of `steps` sides, `radiusKm` around `[lon, lat]`. */
export function circle(lonDeg: number, latDeg: number, radiusKm: number, steps = 64): Polygon {
  const ring: [number, number][] = [];
  for (let step = 0; step < steps; step += 1) {
    ring.push(destination(lonDeg, latDeg, radiusKm, (360 * step) / steps));
  }
  const first = ring[0];
  if (first !== undefined) {
    ring.push(first);
  }
  return { type: "Polygon", coordinates: [ring] };
}

/** The dashboard's graticule (graticule.ts) as GeoJSON lines, weight kept. */
export function graticuleCollection(): FeatureCollection<LineString, { weight: string }> {
  const features: Feature<LineString, { weight: string }>[] = graticule().map((line) => ({
    type: "Feature",
    properties: { weight: line.weight },
    geometry: { type: "LineString", coordinates: line.points.map(([lat, lon]) => [lon, lat]) },
  }));
  return { type: "FeatureCollection", features };
}
