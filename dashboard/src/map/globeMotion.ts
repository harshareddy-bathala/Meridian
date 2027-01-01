// What moves on the globe, and how often (D-409): its first framing, the
// kiosk's slow turn, and how often a satellite is drawn again.

import type { Map as MapLibreMap } from "maplibre-gl";

import type { LonLat } from "./geometry";

/** The share of its frame's shorter side the globe fills when it opens. */
const GLOBE_SHARE = 0.86;

/** Once round in four minutes: a screen on a wall, read from across a room. */
const TURN_DEG_PER_S = 1.5;
const TURN_MS = 50;

/** A low satellite's ground track covers about this much of the Earth each second. */
const SATELLITE_DEG_PER_S = 0.06;

/** A step this small reads as movement, not as a jump. */
const STEP_PX = 0.25;

/** Ten times a second, and no faster however close the reader is. */
export const MOVE_FASTEST_MS = 100;
const MOVE_SLOWEST_MS = 1000;

/**
 * How long a satellite may stand still before the reader could see it jump. On
 * the whole globe it crosses a pixel in three seconds, so it is drawn about once
 * a second; close in, ten times.
 */
export function moveEveryMs(zoom: number): number {
  const pxPerSecond = SATELLITE_DEG_PER_S * ((512 * 2 ** zoom) / 360);
  return Math.min(MOVE_SLOWEST_MS, Math.max(MOVE_FASTEST_MS, (1000 * STEP_PX) / pxPerSecond));
}

/** MapLibre's camera stands close enough that the globe looks this much smaller than its own diameter. */
const SEEN_SHARE = 0.8;

/** The zoom at which the globe looks `share` of `sizePx` across; its own diameter is 512·2^z/π. */
export function globeZoom(sizePx: number, share = GLOBE_SHARE): number {
  const zoom = Math.log2((share * sizePx * Math.PI) / (512 * SEEN_SHARE));
  return Math.min(3, Math.max(0, zoom));
}

/** The whole globe, with the stations facing the reader. */
export function frameGlobe(map: MapLibreMap, facing: LonLat): void {
  const { clientHeight, clientWidth } = map.getContainer();
  const [lon, lat] = facing;
  // A globe seen from high latitude hides half the stations; a mild tilt shows both.
  map.jumpTo({ zoom: globeZoom(Math.min(clientHeight, clientWidth)), center: [lon, Math.max(-30, Math.min(30, lat))] });
}

/** Turn the globe eastward until the returned function is called. */
export function turnGlobe(map: MapLibreMap): () => void {
  const timer = window.setInterval(() => {
    if (!document.hidden) {
      const centre = map.getCenter();
      map.setCenter([centre.lng + (TURN_DEG_PER_S * TURN_MS) / 1000, centre.lat]);
    }
  }, TURN_MS);
  return () => {
    window.clearInterval(timer);
  };
}
