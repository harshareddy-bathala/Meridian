// The night side of the imagery (D-409): NASA's Earth at Night, shown only where
// it is night. MapLibre cannot cut a raster to a shape, so each tile is fetched
// from this origin, faded out pixel by pixel where the Sun is up, and handed
// over as a picture. The arithmetic is here, apart from the canvas that needs a
// browser, so it is tested on its own.

import type { LonLat } from "./geometry";
import { nightShare } from "./sun";

/** The scheme MapLibre asks this module for. */
export const NIGHT_PROTOCOL = "night";

/** The Earth at night, cut beside the day by deploy/tools/make_earth_tiles.py. */
export const EARTH_NIGHT_TILES = "/assets/earth-night/{z}/{x}/{y}.jpg";

const RAD = Math.PI / 180;
const TILE = /^night:\/\/(-?\d+)\/(-?\d+)(\/assets\/earth-night\/(\d+)\/(\d+)\/(\d+)\.jpg)$/;

/** The tiles for a Sun overhead here. To the degree: a new address, so new tiles, every four minutes. */
export function nightTileUrl([lonDeg, latDeg]: LonLat): string {
  return `${NIGHT_PROTOCOL}://${String(Math.round(lonDeg))}/${String(Math.round(latDeg))}${EARTH_NIGHT_TILES}`;
}

export interface NightTile {
  sun: LonLat;
  path: string;
  z: number;
  x: number;
  y: number;
}

/** What a tile's address asks for, or null for one this module did not write. */
export function parseNightTile(url: string): NightTile | null {
  const found = TILE.exec(url);
  if (found === null) {
    return null;
  }
  const [, lon, lat, path = "", z, x, y] = found;
  return { sun: [Number(lon), Number(lat)], path, z: Number(z), x: Number(x), y: Number(y) };
}

/** Fade a tile's pixels (RGBA, `size` square) out wherever the Sun is up. */
export function fadeDay(pixels: Uint8ClampedArray, size: number, tile: NightTile): void {
  const world = size * 2 ** tile.z;
  const [sunLon, sunLat] = tile.sun;
  const across = Array.from({ length: size }, (_, column) => {
    const lonDeg = ((tile.x * size + column + 0.5) / world) * 360 - 180;
    return Math.cos((lonDeg - sunLon) * RAD) * Math.cos(sunLat * RAD);
  });
  for (let row = 0; row < size; row += 1) {
    const lat = Math.atan(Math.sinh(Math.PI * (1 - (2 * (tile.y * size + row + 0.5)) / world)));
    const up = Math.sin(lat) * Math.sin(sunLat * RAD);
    for (const [column, east] of across.entries()) {
      pixels[(row * size + column) * 4 + 3] = 255 * nightShare(up + Math.cos(lat) * east);
    }
  }
}

/** MapLibre's loader for NIGHT_PROTOCOL: one faded tile. */
export async function loadNightTile(
  request: { url: string },
  abort: AbortController,
): Promise<{ data: ImageBitmap }> {
  const tile = parseNightTile(request.url);
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (tile === null || context === null) {
    throw new Error(`/assets/earth-night: cannot draw ${request.url}`);
  }
  const response = await fetch(tile.path, { signal: abort.signal });
  if (!response.ok) {
    throw new Error(`${tile.path}: HTTP ${String(response.status)}`);
  }
  const picture = await createImageBitmap(await response.blob());
  canvas.width = picture.width;
  canvas.height = picture.height;
  context.drawImage(picture, 0, 0);
  picture.close();
  const image = context.getImageData(0, 0, canvas.width, canvas.height);
  fadeDay(image.data, canvas.width, tile);
  context.putImageData(image, 0, 0);
  return { data: await createImageBitmap(canvas) };
}
