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
    const response = await fetch(BASEMAP_MANIFEST, {
      headers: { Accept: "application/json" },
    });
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

/** How borders and names are painted: over the imagery, or on the chart. */
export interface OverPaint {
  border: string;
  /** Country borders at this opacity, region borders at half of it. */
  borderOpacity: number;
  name: string;
  waterName: string;
  halo: string;
}

/** Over imagery, the same in both themes: light names on a dark halo read over any ground. */
export const OVER_IMAGERY: OverPaint = {
  border: "#ffffff",
  borderOpacity: 0.6,
  name: "#f4f2ec",
  waterName: "#bcd6ee",
  halo: "rgba(8, 9, 13, 0.85)",
};

function repaint(layer: LayerSpecification, paint: OverPaint): LayerSpecification {
  if (layer.type === "line") {
    const country = layer.id === "boundaries_country";
    return {
      ...layer,
      paint: {
        ...layer.paint,
        "line-color": paint.border,
        "line-opacity": country ? paint.borderOpacity : paint.borderOpacity / 2,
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
      "text-color": water ? paint.waterName : paint.name,
      "text-halo-color": paint.halo,
      "text-halo-width": 1.4,
      "text-halo-blur": 0.5,
    },
  };
}

/** Borders and place names from the basemap, painted for the ground under them. */
export function basemapLayers(paint: OverPaint = OVER_IMAGERY): LayerSpecification[] {
  return layers("basemap", namedFlavor("light"), { lang: "en" })
    .filter((layer) => OVER_THE_EARTH.has(layer.id))
    .map((layer) => repaint(layer, paint));
}
