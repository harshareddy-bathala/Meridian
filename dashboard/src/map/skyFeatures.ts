// What the map draws above the ground (D-409): each satellite where the
// platform's samples put it now, where it is above the horizon, the track it is
// predicted to follow, and a line from a station to its satellite for each pass
// predicted to be under way. Nothing here propagates an orbit: a position is
// taken between the platform's samples (CLAUDE.md rule 1), and past the last of
// them the satellite stays where it was last predicted, marked expired.

import type { Feature, FeatureCollection, LineString, Point, Polygon } from "geojson";

import type { SubsolarPoint } from "../conditions";
import { passesUnderWay, type Assignment } from "../schedule";
import type { Station } from "../stations";
import { expiredAt, positionAt, trackAhead, type Place, type SatelliteTrack } from "../tracks";
import { capEdge, cap, greatCircle, horizonRadiusDeg, unwrap, type LonLat } from "./geometry";
import { nightBands, sunOverheadAt } from "./sun";

export interface SatelliteProperties {
  satelliteId: string;
  /** Its name as the map writes it, with "track expired" when it has. */
  label: string;
  expired: boolean;
}

export interface PassLinkProperties {
  satelliteId: string;
  stationId: string;
  simulated: boolean;
}

/** What the sky layers are drawn from. */
export interface SkyData {
  tracks: SatelliteTrack[];
  passes: Assignment[];
  sun: SubsolarPoint | null;
  /** The instant to draw, when what is held is a kept copy or a read failed; null to follow the clock. */
  heldAtMs: number | null;
}

export const EMPTY_SKY: SkyData = { tracks: [], passes: [], sun: null, heldAtMs: null };

/** The instant the sky is drawn at. */
export function skyTime(sky: SkyData): number {
  return sky.heldAtMs ?? Date.now();
}

/** Where a satellite is drawn: now, or where its track ended; null before its track begins. */
export function placeOf(one: SatelliteTrack, nowMs: number): { place: Place; expired: boolean } | null {
  const end = expiredAt(one.track, nowMs);
  const place = positionAt(one.track, end ?? nowMs);
  return place === null ? null : { place, expired: end !== null };
}

function lonLat(place: Place): LonLat {
  return [place.lonDeg, place.latDeg];
}

export function satellitePoints(sky: SkyData, nowMs: number): FeatureCollection<Point, SatelliteProperties> {
  const features = sky.tracks.flatMap((one): Feature<Point, SatelliteProperties>[] => {
    const at = placeOf(one, nowMs);
    if (at === null) {
      return [];
    }
    const label = at.expired ? `${one.name}, track expired` : one.name;
    return [
      {
        type: "Feature",
        geometry: { type: "Point", coordinates: lonLat(at.place) },
        properties: { satelliteId: one.satelliteId, label, expired: at.expired },
      },
    ];
  });
  return { type: "FeatureCollection", features };
}

/** Where each satellite is above the horizon now: an area, and its edge as a line of its own. */
export function footprints(sky: SkyData, nowMs: number): FeatureCollection<Polygon | LineString> {
  const features = sky.tracks.flatMap((one): Feature<Polygon | LineString>[] => {
    const at = positionAt(one.track, nowMs);
    if (at === null) {
      return [];
    }
    const radius = horizonRadiusDeg(at.altKm);
    const edge = capEdge(lonLat(at), radius);
    const properties = { satelliteId: one.satelliteId };
    return [
      { type: "Feature", properties, geometry: cap(lonLat(at), radius) },
      {
        type: "Feature",
        properties,
        geometry: { type: "LineString", coordinates: unwrap([...edge, ...edge.slice(0, 1)]) },
      },
    ];
  });
  return { type: "FeatureCollection", features };
}

export function satelliteTracks(sky: SkyData, nowMs: number): FeatureCollection<LineString> {
  const features = sky.tracks
    .map((one) => ({ id: one.satelliteId, line: trackAhead(one.track, nowMs) }))
    .filter(({ line }) => line.length > 1)
    .map(
      ({ id, line }): Feature<LineString> => ({
        type: "Feature",
        properties: { satelliteId: id },
        geometry: { type: "LineString", coordinates: line },
      }),
    );
  return { type: "FeatureCollection", features };
}

/**
 * A line from each station predicted to be receiving now to the point under its
 * satellite. The passes are public to the whole minute, widened, so a line is a
 * prediction that reception is possible and never a report that it happened.
 */
export function passLinks(
  sky: SkyData,
  stations: Station[],
  nowMs: number,
): FeatureCollection<LineString, PassLinkProperties> {
  const byStation = new Map(stations.map((one) => [one.stationId, one]));
  const byId = new Map(sky.tracks.map((one) => [one.satelliteId, one]));
  const features = passesUnderWay(sky.passes, nowMs).flatMap((pass): Feature<LineString, PassLinkProperties>[] => {
    const station = byStation.get(pass.stationId);
    const at = positionAt(byId.get(pass.satelliteId)?.track ?? [], nowMs);
    if (station === undefined || at === null) {
      return [];
    }
    const { satelliteId, stationId, simulated } = pass;
    return [
      {
        type: "Feature",
        geometry: { type: "LineString", coordinates: greatCircle([station.lonDeg, station.latDeg], lonLat(at)) },
        properties: { satelliteId, stationId, simulated },
      },
    ];
  });
  return { type: "FeatureCollection", features };
}

/** Where the Sun is overhead at the instant the sky is drawn at, when the platform has said. */
export function sunOverhead(sky: SkyData, nowMs: number): LonLat | null {
  return sky.sun === null ? null : sunOverheadAt(sky.sun, nowMs);
}

export function nightAt(sky: SkyData, nowMs: number) {
  return nightBands(sunOverhead(sky, nowMs));
}
