// Pure geometry for the map (D-408): no MapLibre and no browser, so it is
// tested on its own.
//
// Only shapes the dashboard draws around what the API already published: a
// ring for how coarsely a station's position is published, and the graticule
// as GeoJSON. Nothing here propagates an orbit (ARCHITECTURE.md rule 2).

import type { Feature, FeatureCollection, LineString, Polygon } from "geojson";

import { graticule } from "../graticule";

/** Longitude then latitude, in degrees: GeoJSON's order. */
export type LonLat = [number, number];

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

/** Longitude east into -180..180. */
export function wrap(lonDeg: number): number {
  return ((((lonDeg + 180) % 360) + 360) % 360) - 180;
}

type Vector = [number, number, number];

function toVector([lonDeg, latDeg]: LonLat): Vector {
  const lat = latDeg * RAD;
  const lon = lonDeg * RAD;
  return [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
}

/** The point `share` of the way from one to the other along the great circle. */
export function alongGreatCircle(from: LonLat, to: LonLat, share: number): LonLat {
  const [ax, ay, az] = toVector(from);
  const [bx, by, bz] = toVector(to);
  const angle = Math.acos(Math.min(1, Math.max(-1, ax * bx + ay * by + az * bz)));
  if (angle < 1e-9) {
    return from;
  }
  const a = Math.sin((1 - share) * angle) / Math.sin(angle);
  const b = Math.sin(share * angle) / Math.sin(angle);
  const z = a * az + b * bz;
  return [Math.atan2(a * ay + b * by, a * ax + b * bx) / RAD, Math.asin(Math.min(1, Math.max(-1, z))) / RAD];
}

/**
 * The same points with no jump at the antimeridian: each longitude within half
 * a turn of the one before, so a line across it is drawn as one line. MapLibre
 * takes longitudes past 180 and draws them where they belong.
 */
export function unwrap(points: LonLat[]): LonLat[] {
  let previous: number | undefined;
  return points.map(([lon, lat]) => {
    previous = previous === undefined ? lon : previous + wrap(lon - previous);
    return [previous, lat];
  });
}

/** The great circle between two points, as a line a map can draw. */
export function greatCircle(from: LonLat, to: LonLat, steps = 24): LonLat[] {
  return unwrap(Array.from({ length: steps + 1 }, (_, step) => alongGreatCircle(from, to, step / steps)));
}

/** The edge of the circle `radiusDeg` of arc around a point, in order round it. */
export function capEdge([lonDeg, latDeg]: LonLat, radiusDeg: number, steps = 90): LonLat[] {
  const km = radiusDeg * RAD * EARTH_RADIUS_KM;
  return Array.from({ length: steps }, (_, step) => destination(lonDeg, latDeg, km, (360 * step) / steps));
}

/** A cap over a pole, unrolled on the map: its edge from -180 to 180, closed along the pole. */
function polarCap(edge: LonLat[], poleDeg: number): Polygon {
  const points = [...edge].sort((one, other) => one[0] - other[0]);
  const first = points[0] ?? [-180, poleDeg];
  const last = points[points.length - 1] ?? first;
  // Where the edge meets the antimeridian: between its last point and its first.
  const gap = first[0] + 360 - last[0];
  const seam = gap === 0 ? last[1] : last[1] + ((first[1] - last[1]) * (180 - last[0])) / gap;
  const start: LonLat = [-180, seam];
  return {
    type: "Polygon",
    coordinates: [[start, ...points, [180, seam], [180, poleDeg], [-180, poleDeg], start]],
  };
}

/**
 * Everywhere within `radiusDeg` of arc of a point, up to a hemisphere: what a
 * satellite is above the horizon of, and the side of the Earth that is in
 * night. One that holds a pole is closed along it; any other may run past 180.
 */
export function cap(centre: LonLat, radiusDeg: number, steps = 90): Polygon {
  const edge = capEdge(centre, radiusDeg, steps);
  if (90 - Math.abs(centre[1]) < radiusDeg) {
    return polarCap(edge, centre[1] >= 0 ? 90 : -90);
  }
  const ring = unwrap(edge);
  const first = ring[0];
  return { type: "Polygon", coordinates: [first === undefined ? ring : [...ring, first]] };
}

/**
 * How far from the point under it a satellite is above the horizon, in degrees
 * of arc: cos(r) = R / (R + h). The edge is the horizon itself, where nothing
 * is received yet; it is geometry, not a prediction of yield.
 */
export function horizonRadiusDeg(altKm: number): number {
  return Math.acos(EARTH_RADIUS_KM / (EARTH_RADIUS_KM + Math.max(0, altKm))) / RAD;
}

/** The point `distanceKm` from `[lon, lat]` on `bearingDeg`, on a sphere. */
function destination(lonDeg: number, latDeg: number, distanceKm: number, bearingDeg: number): [number, number] {
  const angular = distanceKm / EARTH_RADIUS_KM;
  const lat1 = latDeg * RAD;
  const lon1 = lonDeg * RAD;
  const bearing = bearingDeg * RAD;
  const lat2 = Math.asin(Math.sin(lat1) * Math.cos(angular) + Math.cos(lat1) * Math.sin(angular) * Math.cos(bearing));
  const lon2 =
    lon1 +
    Math.atan2(
      Math.sin(bearing) * Math.sin(angular) * Math.cos(lat1),
      Math.cos(angular) - Math.sin(lat1) * Math.sin(lat2),
    );
  // Normalised to [-180, 180) so a ring near the antimeridian stays one ring.
  return [wrap(lon2 / RAD), lat2 / RAD];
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
