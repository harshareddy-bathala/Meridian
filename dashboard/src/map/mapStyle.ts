// The map's style (D-408): what MapLibre draws, built from data rather than
// fetched, so it is tested without a browser and asks no other origin for
// anything (CLAUDE.md, the independence test).
//
// Layers, bottom to top: the page's ground, the Earth (NASA's Blue Marble, cut
// into tiles under /assets/earth/ and served with the dashboard), the
// graticule, borders and place names when the platform has a basemap
// (basemap.ts), each station's precision ring, and the stations. A station is a
// circle on a halo, solid when physical and hollow when simulated (rule 5),
// which survives greyscale, and its tooltip says it in words; its colour
// is its liveness, from the same tokens the list uses, so the two never
// disagree about what a colour means.

import type { FeatureCollection, LineString, Point, Polygon } from "geojson";
import type { ExpressionSpecification, LayerSpecification, StyleSpecification } from "maplibre-gl";

import { BASEMAP_ATTRIBUTION, BASEMAP_GLYPHS, BASEMAP_TILES, basemapLayers } from "./basemap";
import type { StationProperties } from "./stationFeatures";

export type Projection = "globe" | "mercator";

/** The colours the style takes from the page's CSS custom properties. */
export interface MapColours {
  ground: string;
  surface: string;
  rule: string;
  ink: string;
  online: string;
  stale: string;
  offline: string;
  simulated: string;
}

/** Where the dashboard's Earth tiles are served: the /assets mount (D-081). */
export const EARTH_TILES = "/assets/earth/{z}/{x}/{y}.jpg";

/** The Earth at night, cut beside the day: part of the globe's day and night (D-409). */
export const EARTH_NIGHT_TILES = "/assets/earth-night/{z}/{x}/{y}.jpg";

/** The deepest Earth zoom deploy/tools/make_earth_tiles.py cuts; MapLibre stretches it beyond. */
export const EARTH_MAX_ZOOM = 4;

export const EARTH_ATTRIBUTION = "Earth: NASA Blue Marble";

export interface StyleData {
  graticule: FeatureCollection<LineString, { weight: string }>;
  stations: FeatureCollection<Point, StationProperties>;
  rings: FeatureCollection<Polygon, StationProperties>;
}

function livenessColour(colours: MapColours): ExpressionSpecification {
  return [
    "match",
    ["get", "liveness"],
    "online",
    colours.online,
    "stale",
    colours.stale,
    colours.offline,
  ];
}

/** Each station's precision ring, its halo, then the station itself. */
function stationLayers(colours: MapColours): LayerSpecification[] {
  const colour = livenessColour(colours);
  return [
    { id: "station-rings", type: "fill", source: "rings", paint: { "fill-color": colour, "fill-opacity": 0.12 } },
    {
      id: "station-ring-edges",
      type: "line",
      source: "rings",
      paint: { "line-color": colour, "line-width": 1, "line-dasharray": [2, 2] },
    },
    {
      // A disc of the page's ground under each station, so a marker reads over
      // desert, forest and ocean alike, in either theme: light under the light
      // theme's dark markers, dark under the dark theme's light ones.
      id: "station-halos",
      type: "circle",
      source: "stations",
      paint: { "circle-radius": 10, "circle-color": colours.ground, "circle-opacity": 0.85 },
    },
    {
      id: "stations",
      type: "circle",
      source: "stations",
      paint: {
        "circle-radius": 7,
        "circle-color": colour,
        // Simulated and never-heard stations are hollow, as in the list.
        "circle-opacity": ["case", ["==", ["get", "liveness"], "never_seen"], 0, ["get", "simulated"], 0.1, 0.6],
        "circle-stroke-color": colour,
        "circle-stroke-width": ["case", ["get", "simulated"], 2.5, 2],
      },
    },
  ];
}

/** The ground, the Earth when it is drawn, and the graticule over it. */
function baseLayers(colours: MapColours, earth: boolean): LayerSpecification[] {
  const layers: LayerSpecification[] = [
    { id: "ground", type: "background", paint: { "background-color": colours.surface } },
  ];
  if (earth) {
    layers.push({ id: "earth", type: "raster", source: "earth" });
  }
  layers.push({
    id: "graticule",
    type: "line",
    source: "graticule",
    paint: {
      "line-color": colours.rule,
      "line-opacity": earth ? 0.45 : 1,
      "line-width": ["match", ["get", "weight"], "primary", 1.75, "major", 1, 0.5],
    },
  });
  return layers;
}

function sources(data: StyleData, earth: boolean): StyleSpecification["sources"] {
  const all: StyleSpecification["sources"] = {
    graticule: { type: "geojson", data: data.graticule },
    stations: { type: "geojson", data: data.stations },
    rings: { type: "geojson", data: data.rings },
  };
  if (earth) {
    all.earth = {
      type: "raster",
      tiles: [EARTH_TILES],
      tileSize: 256,
      maxzoom: EARTH_MAX_ZOOM,
      attribution: EARTH_ATTRIBUTION,
    };
  }
  return all;
}

export function buildStyle(
  colours: MapColours,
  projection: Projection,
  data: StyleData,
  earth: boolean,
  /** Borders and names over the Earth, when the platform has a basemap (basemap.ts). */
  basemap = false,
): StyleSpecification {
  const style: StyleSpecification = {
    version: 8,
    projection: { type: projection },
    sources: sources(data, earth),
    layers: [...baseLayers(colours, earth), ...stationLayers(colours)],
  };
  if (basemap) {
    style.glyphs = BASEMAP_GLYPHS;
    style.sources.basemap = { type: "vector", url: BASEMAP_TILES, attribution: BASEMAP_ATTRIBUTION };
    // Over the graticule, under the stations: a name never hides a station.
    const firstStation = style.layers.findIndex((layer) => layer.id === "station-rings");
    style.layers.splice(firstStation, 0, ...basemapLayers());
  }
  return style;
}

/** The page's own colours, read where the style needs them. */
export function readColours(element: Element): MapColours {
  const css = getComputedStyle(element);
  const read = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  return {
    ground: read("--bg", "#F6F4EF"),
    surface: read("--surface", "#EDEAE3"),
    rule: read("--rule", "#CFC8BB"),
    ink: read("--ink", "#16181D"),
    online: read("--online", "#1f6f8b"),
    stale: read("--stale", "#8a5a00"),
    offline: read("--offline", "#6b6f76"),
    simulated: read("--simulated", "#5B3FA0"),
  };
}
