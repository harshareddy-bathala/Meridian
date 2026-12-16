// The vector basemap, when the platform has one installed (D-408): country and
// region borders and place names, drawn over the Earth from an OpenStreetMap
// extract the platform serves at /basemap/.
//
// Whether one is installed is the manifest's to say: the platform serves
// /basemap/ only once deploy/tools/fetch_basemap.py has written it. No manifest,
// or one this build cannot read, and the map draws the Earth and the graticule
// alone, as it is built to.

import type { LayerSpecification } from "maplibre-gl";
import { layers, namedFlavor } from "@protomaps/basemaps";

export interface Basemap {
  build: string;
  maxZoom: number;
}

export const BASEMAP_MANIFEST = "/basemap/manifest.json";
export const BASEMAP_TILES = "pmtiles:///basemap/world.pmtiles";
export const BASEMAP_GLYPHS = "/basemap/fonts/{fontstack}/{range}.pbf";

/**
 * The credit OpenStreetMap's licence asks for, as the map shows it. A constant,
 * not the manifest's text: MapLibre renders a credit as HTML.
 */
export const BASEMAP_ATTRIBUTION =
  '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>, Protomaps';

export function decodeBasemap(value: unknown): Basemap | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const fields = value as Record<string, unknown>;
  const { schema, build, max_zoom: maxZoom } = fields;
  if (schema !== "basemap-1" || typeof build !== "string" || typeof maxZoom !== "number") {
    return null;
  }
  return { build, maxZoom };
}

/** The installed basemap, or null when there is none or it cannot be read. */
export async function fetchBasemap(): Promise<Basemap | null> {
  try {
    const response = await fetch(BASEMAP_MANIFEST, { headers: { Accept: "application/json" } });
    return response.ok ? decodeBasemap(await response.json()) : null;
  } catch {
    return null;
  }
}

/** The Protomaps layers drawn over the Earth: borders and names, nothing that needs an icon. */
const OVER_THE_EARTH = new Set([
  "boundaries_country",
  "boundaries",
  "water_label_ocean",
  "water_label_lakes",
  "earth_label_islands",
  "places_region",
  "places_country",
  "places_locality",
  "places_subplace",
]);

/** Names over imagery, the same in both themes: the Earth under them is. */
const NAME = "#f4f2ec";
const WATER_NAME = "#bcd6ee";
const HALO = "rgba(8, 9, 13, 0.85)";

function overImagery(layer: LayerSpecification): LayerSpecification {
  if (layer.type === "line") {
    const country = layer.id === "boundaries_country";
    return {
      ...layer,
      paint: {
        ...layer.paint,
        "line-color": "#ffffff",
        "line-opacity": country ? 0.6 : 0.3,
        "line-width": country ? 0.9 : 0.6,
      },
    };
  }
  if (layer.type !== "symbol") {
    return layer;
  }
  // A town's dot is an icon from a sprite the platform does not serve: dropped,
  // and the name kept.
  const layout = { ...layer.layout };
  delete layout["icon-image"];
  const water = layer.id.startsWith("water_");
  return {
    ...layer,
    layout,
    paint: {
      ...layer.paint,
      "text-color": water ? WATER_NAME : NAME,
      "text-halo-color": HALO,
      "text-halo-width": 1.4,
      "text-halo-blur": 0.5,
    },
  };
}

/**
 * Borders and place names, drawn for imagery rather than for Protomaps' own
 * land colours: light names on a dark halo and pale borders read over ocean,
 * desert and forest alike, in either theme.
 */
export function basemapLayers(): LayerSpecification[] {
  return layers("basemap", namedFlavor("light"), { lang: "en" })
    .filter((layer) => OVER_THE_EARTH.has(layer.id))
    .map(overImagery);
}
