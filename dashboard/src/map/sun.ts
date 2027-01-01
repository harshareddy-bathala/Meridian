// Day and night on the map (D-409), from the one point the platform serves:
// where the Sun is overhead (D-411). The night side is the half of the Earth
// centred on the point opposite it, and twilight is the three bands inside its
// edge, each six degrees of the Sun's depth further in.

import type { FeatureCollection, Polygon } from "geojson";

import type { SubsolarPoint } from "../conditions";
import { cap, wrap, type LonLat } from "./geometry";

const DAY_MS = 86_400_000;
const RAD = Math.PI / 180;

/** How deep the Sun is at each band's edge: sunset, then civil, nautical and astronomical dusk. */
const DEPTHS_DEG = [0, 6, 12, 18] as const;

/** The depth at which the night imagery is drawn at full strength. */
const FULL_NIGHT_DEG = 12;

/**
 * The subsolar point at `nowMs`: the one served, moved west with the Earth's
 * turn since. It is served often enough that the Sun's own motion, under half
 * a degree a day, does not show.
 */
export function sunOverheadAt(sun: SubsolarPoint, nowMs: number): LonLat {
  return [wrap(sun.lonDeg - (360 * (nowMs - sun.at)) / DAY_MS), sun.latDeg];
}

/** The night side, and each twilight band inside it, drawn one over another. */
export function nightBands(overhead: LonLat | null): FeatureCollection<Polygon, { depthDeg: number }> {
  if (overhead === null) {
    return { type: "FeatureCollection", features: [] };
  }
  const opposite: LonLat = [wrap(overhead[0] + 180), -overhead[1]];
  return {
    type: "FeatureCollection",
    features: DEPTHS_DEG.map((depthDeg) => ({
      type: "Feature",
      properties: { depthDeg },
      geometry: cap(opposite, 90 - depthDeg, 180),
    })),
  };
}

/** How much of the night imagery shows where the Sun's height has this sine: 0 by day, 1 in full night. */
export function nightShare(sinHeight: number): number {
  const deepest = Math.sin(FULL_NIGHT_DEG * RAD);
  const share = Math.min(1, Math.max(0, -sinHeight / deepest));
  return share * share * (3 - 2 * share);
}
