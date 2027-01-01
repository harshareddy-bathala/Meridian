// Where each tracked satellite is, and where it goes next (D-361).
//
// /api/v1/satellites/tracks: a point a minute for ninety minutes, sampled on
// the platform by the orbit service. The browser propagates nothing: between
// two points it follows the great circle, which at a minute's spacing is within
// a few kilometres of the ground track at the scale a world map is read at.
// Past the last point there is no position, and the view says the track has
// expired rather than letting the satellite vanish (D-409).

import { getJson, type Fetcher } from "./api";
import { asBoolean, asNumber, asObject, asOneOf, asString, DecodeError } from "./decode";
import { alongGreatCircle, unwrap, type LonLat } from "./map/geometry";

export interface TrackPoint {
  /** Milliseconds since the epoch, so a point is compared without parsing. */
  t: number;
  latDeg: number;
  lonDeg: number;
  /** Height above the ellipsoid, to the kilometre (D-411). */
  altKm: number;
}

export interface SatelliteTrack {
  satelliteId: string;
  name: string;
  isActive: boolean;
  elementSetEpoch: string;
  elementSetAgeS: number;
  elementSetSource: string;
  track: TrackPoint[];
}

export const OMISSION_REASONS = ["no_element_set", "propagation_failed", "over_limit"] as const;

export interface OmittedSatellite {
  satelliteId: string;
  name: string;
  reason: (typeof OMISSION_REASONS)[number];
}

export interface SatelliteTracks {
  at: string;
  satellites: SatelliteTrack[];
  omitted: OmittedSatellite[];
}

function decodePoint(value: unknown, path: string): TrackPoint {
  const fields = asObject(value, path);
  const t = Date.parse(asString(fields, "t", path));
  if (Number.isNaN(t)) {
    throw new DecodeError(`${path}.t`, "an instant");
  }
  return {
    t,
    latDeg: asNumber(fields, "lat_deg", path),
    lonDeg: asNumber(fields, "lon_deg", path),
    altKm: asNumber(fields, "alt_km", path),
  };
}

function asArray(value: unknown, path: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new DecodeError(path, "an array");
  }
  return value;
}

function decodeTrack(value: unknown, path: string): SatelliteTrack {
  const fields = asObject(value, path);
  return {
    satelliteId: asString(fields, "satellite_id", path),
    name: asString(fields, "name", path),
    isActive: asBoolean(fields, "is_active", path),
    elementSetEpoch: asString(fields, "element_set_epoch", path),
    elementSetAgeS: asNumber(fields, "element_set_age_s", path),
    elementSetSource: asString(fields, "element_set_source", path),
    track: asArray(fields.track, `${path}.track`).map((one, index) =>
      decodePoint(one, `${path}.track[${String(index)}]`),
    ),
  };
}

export function decodeTracks(body: unknown): SatelliteTracks {
  const path = "tracks";
  const fields = asObject(body, path);
  return {
    at: asString(fields, "at", path),
    satellites: asArray(fields.satellites, `${path}.satellites`).map((one, index) =>
      decodeTrack(one, `${path}.satellites[${String(index)}]`),
    ),
    omitted: asArray(fields.omitted, `${path}.omitted`).map((one, index) => {
      const at = `${path}.omitted[${String(index)}]`;
      const held = asObject(one, at);
      return {
        satelliteId: asString(held, "satellite_id", at),
        name: asString(held, "name", at),
        reason: asOneOf(held, "reason", OMISSION_REASONS, at),
      };
    }),
  };
}

export async function fetchTracks(fetcher: Fetcher, signal: AbortSignal): Promise<SatelliteTracks> {
  return decodeTracks(await getJson(fetcher, "/api/v1/satellites/tracks", "the satellite tracks", signal));
}

/** Where a satellite is drawn: the point under it, and its height. */
export interface Place {
  latDeg: number;
  lonDeg: number;
  altKm: number;
}

/**
 * Where the satellite is at ``nowMs``, along the great circle between the two
 * points around it; null outside the track, where nothing was sampled.
 */
export function positionAt(track: TrackPoint[], nowMs: number): Place | null {
  const next = track.findIndex((one) => nowMs <= one.t);
  const after = track[next];
  if (after === undefined) {
    return null;
  }
  const before = track[next - 1];
  if (before === undefined) {
    return after.t === nowMs ? { latDeg: after.latDeg, lonDeg: after.lonDeg, altKm: after.altKm } : null;
  }
  const share = (nowMs - before.t) / (after.t - before.t);
  const [lonDeg, latDeg] = alongGreatCircle([before.lonDeg, before.latDeg], [after.lonDeg, after.latDeg], share);
  return { latDeg, lonDeg, altKm: before.altKm + (after.altKm - before.altKm) * share };
}

/** When the track ran out, if it has by ``nowMs``; null while it still covers now. */
export function expiredAt(track: TrackPoint[], nowMs: number): number | null {
  const last = track[track.length - 1];
  return last !== undefined && last.t < nowMs ? last.t : null;
}

/** The track from where the satellite is at ``nowMs`` to its end, as one unbroken line. */
export function trackAhead(track: TrackPoint[], nowMs: number): LonLat[] {
  const here = positionAt(track, nowMs);
  const ahead = track.filter((one) => one.t > nowMs).map((one): LonLat => [one.lonDeg, one.latDeg]);
  return unwrap(here === null ? ahead : [[here.lonDeg, here.latDeg], ...ahead]);
}

/** "orbit 6 h old", "orbit 2.4 days old", with the warning a stale one deserves. */
export function describeOrbitAge(ageS: number, staleDays: number): string {
  const days = ageS / 86_400;
  const age = days < 1 ? `orbit ${String(Math.max(0, Math.round(ageS / 3600)))} h old` : `orbit ${days.toFixed(1)} days old`;
  return days > staleDays ? `${age}: its position may be off by hundreds of kilometres` : age;
}

const OMISSION_WORDS: Record<OmittedSatellite["reason"], string> = {
  no_element_set: "no orbit is held for it",
  propagation_failed: "its orbit could not be propagated",
  over_limit: "the catalogue is longer than one map draws",
};

/** "Meteor-M2-4 is not drawn: no orbit is held for it." */
export function describeOmission(one: OmittedSatellite): string {
  return `${one.name} is not drawn: ${OMISSION_WORDS[one.reason]}.`;
}
