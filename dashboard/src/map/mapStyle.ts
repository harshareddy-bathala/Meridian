// The map's style (D-408, D-409): what MapLibre draws, built from data rather
// than fetched, so it is tested without a browser and asks no other origin for
// anything (CLAUDE.md, the independence test).
//
// Two grounds. The chart, when the platform has a basemap: land and sea from
// the basemap's polygons, a coastline in ink, borders and names, all in the
// page's own colours (chartLayers.ts). The imagery: NASA's Blue Marble, cut
// into tiles under /assets/earth/ and served with the dashboard, with borders
// and names over it when there is a basemap. Without a basemap there is only
// the imagery.
//
// Over either ground, bottom to top: the graticule, each station's precision
// ring, the stations, then the sky (skyLayers.ts). A station is a circle on a
// halo, solid when physical and hollow when simulated (rule 5), which survives
// greyscale, and its tooltip says it in words; its colour is its liveness,
// from the same tokens the list uses.

import type { FeatureCollection, GeoJSON, LineString, Point, Polygon } from "geojson";
import type { ExpressionSpecification, LayerSpecification, StyleSpecification } from "maplibre-gl";

import { BASEMAP_ATTRIBUTION, BASEMAP_GLYPHS, BASEMAP_TILES, basemapLayers, OVER_IMAGERY } from "./basemap";
import { chartGround } from "./chartLayers";
import type { LonLat } from "./geometry";
import { nightTileUrl } from "./nightTiles";
import { footprintLayers, SKY_OVER_IMAGERY, skyLayers } from "./skyLayers";
import type { StationProperties } from "./stationFeatures";

export type Projection = "globe" | "mercator";

/** What the Earth is drawn as. */
export type Ground = "chart" | "imagery";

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
  signal: string;
  trace: string;
  land: string;
  water: string;
  coast: string;
  border: string;
  grid: string;
  name: string;
  waterName: string;
  /** Laid over the night side once for each band of twilight, so it deepens inwards. */
  night: string;
}

/** Where the dashboard's Earth tiles are served: the /assets mount (D-081). */
export const EARTH_TILES = "/assets/earth/{z}/{x}/{y}.jpg";

/** The deepest Earth zoom deploy/tools/make_earth_tiles.py cuts; MapLibre stretches it beyond. */
export const EARTH_MAX_ZOOM = 4;

export const EARTH_ATTRIBUTION = "Earth: NASA Blue Marble and Earth at Night";

/** The sources redrawn as time passes, and what each holds (skyFeatures.ts). */
export const SKY_SOURCES = ["night", "footprints", "satellite-tracks", "pass-links", "satellites"] as const;

export type SkySource = (typeof SKY_SOURCES)[number];

export interface StyleData {
  graticule: FeatureCollection<LineString, { weight: string }>;
  stations: FeatureCollection<Point, StationProperties>;
  rings: FeatureCollection<Polygon, StationProperties>;
  sky: Record<SkySource, GeoJSON>;
  /** Where the Sun is overhead; null when the platform has not said, and no night is drawn. */
  sun: LonLat | null;
}

export interface StyleOptions {
  projection: Projection;
  /** Whether the Earth tiles are drawn: false only in tests of the bare ground. */
  earth: boolean;
  /** Whether the platform has a basemap (basemap.ts). */
  basemap: boolean;
  /** The chart, or the imagery; the chart needs a basemap. */
  ground: Ground;
}

function livenessColour(colours: MapColours): ExpressionSpecification {
  return ["match", ["get", "liveness"], "online", colours.online, "stale", colours.stale, colours.offline];
}

/** Each station's precision ring, its halo, then the station itself. */
function stationLayers(colours: MapColours): LayerSpecification[] {
  const colour = livenessColour(colours);
  return [
    { id: "station-rings", type: "fill", source: "rings", paint: { "fill-color": colour, "fill-opacity": 0.08 } },
    {
      id: "station-ring-edges",
      type: "line",
      source: "rings",
      paint: { "line-color": colour, "line-width": 0.8, "line-opacity": 0.6, "line-dasharray": [2, 2] },
    },
    {
      // A disc of the page's ground under each station, so a marker reads over
      // any ground, in either theme.
      id: "station-halos",
      type: "circle",
      source: "stations",
      paint: { "circle-radius": 7.5, "circle-color": colours.ground, "circle-opacity": 0.9 },
    },
    {
      id: "stations",
      type: "circle",
      source: "stations",
      paint: {
        "circle-radius": 5,
        "circle-color": colour,
        // Simulated and never-heard stations are hollow, as in the list.
        "circle-opacity": ["case", ["==", ["get", "liveness"], "never_seen"], 0, ["get", "simulated"], 0, 1],
        "circle-stroke-color": colour,
        "circle-stroke-width": 1.8,
      },
    },
  ];
}

function graticule(colours: MapColours, options: StyleOptions): LayerSpecification {
  const chart = options.ground === "chart";
  return {
    id: "graticule",
    type: "line",
    source: "graticule",
    paint: {
      "line-color": chart ? colours.grid : colours.rule,
      "line-opacity": chart ? 1 : options.earth ? 0.45 : 1,
      "line-width": ["match", ["get", "weight"], "primary", 1.25, "major", 0.8, 0.4],
    },
  };
}

/** The ground the graticule and stations are drawn on. */
function groundLayers(colours: MapColours, options: StyleOptions, night: boolean): LayerSpecification[] {
  if (options.ground === "chart") {
    return [
      { id: "ground", type: "background", paint: { "background-color": colours.water } },
      ...chartGround(colours),
      // No edge: the bands only deepen, and a line would read as a border.
      { id: "night", type: "fill", source: "night", paint: { "fill-color": colours.night, "fill-antialias": false } },
    ];
  }
  const layers: LayerSpecification[] = [
    { id: "ground", type: "background", paint: { "background-color": colours.surface } },
  ];
  if (options.earth) {
    layers.push({ id: "earth", type: "raster", source: "earth" });
    if (night) {
      layers.push({ id: "earth-night", type: "raster", source: "earth-night" });
    }
  }
  return layers;
}

function sources(data: StyleData, options: StyleOptions): StyleSpecification["sources"] {
  const all: StyleSpecification["sources"] = {
    graticule: { type: "geojson", data: data.graticule },
    stations: { type: "geojson", data: data.stations },
    rings: { type: "geojson", data: data.rings },
  };
  for (const name of SKY_SOURCES) {
    all[name] = { type: "geojson", data: data.sky[name] };
  }
  if (options.earth && options.ground === "imagery") {
    const raster = { type: "raster", tileSize: 256, maxzoom: EARTH_MAX_ZOOM } as const;
    all.earth = { ...raster, tiles: [EARTH_TILES], attribution: EARTH_ATTRIBUTION };
    if (data.sun !== null) {
      all["earth-night"] = { ...raster, tiles: [nightTileUrl(data.sun)] };
    }
  }
  if (options.basemap) {
    all.basemap = { type: "vector", url: BASEMAP_TILES, attribution: BASEMAP_ATTRIBUTION };
  }
  return all;
}

function overPaint(colours: MapColours, ground: Ground) {
  if (ground === "imagery") {
    return OVER_IMAGERY;
  }
  return {
    border: colours.border,
    borderOpacity: 1,
    name: colours.name,
    waterName: colours.waterName,
    halo: colours.land,
  };
}

export function buildStyle(colours: MapColours, data: StyleData, options: StyleOptions): StyleSpecification {
  // A chart needs the basemap's land and sea; without one the imagery is the Earth.
  const settled: StyleOptions = { ...options, ground: options.basemap ? options.ground : "imagery" };
  const sky = settled.ground === "imagery" ? SKY_OVER_IMAGERY : colours;
  const style: StyleSpecification = {
    version: 8,
    projection: { type: settled.projection },
    sources: sources(data, settled),
    layers: [
      ...groundLayers(colours, settled, data.sun !== null),
      graticule(colours, settled),
      ...(settled.basemap ? basemapLayers(overPaint(colours, settled.ground)) : []),
      ...footprintLayers(sky),
      ...stationLayers(colours),
      ...skyLayers(sky, settled.basemap),
    ],
  };
  if (settled.basemap) {
    style.glyphs = BASEMAP_GLYPHS;
  }
  // Space around the globe is the page's own ground.
  style.sky = { "sky-color": colours.ground, "atmosphere-blend": 0 };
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
    signal: read("--signal", "#1F6F47"),
    trace: read("--trace", "#7F5A1C"),
    land: read("--map-land", "#F8F6F1"),
    water: read("--map-water", "#E2E4E0"),
    coast: read("--map-coast", "#7E786C"),
    border: read("--map-border", "#ADA597"),
    grid: read("--map-grid", "#D3CCBF"),
    name: read("--map-name", "#4F545D"),
    waterName: read("--map-water-name", "#6C7A80"),
    night: read("--map-night", "rgba(22, 24, 29, 0.07)"),
  };
}
