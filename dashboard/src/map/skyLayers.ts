// How the sky is drawn (D-409), in the site's signal colours and with their
// meanings: amber is predicted, so a track is a dashed amber line; green is a
// link, so a pass predicted to be under way is a green line from the station to
// its satellite. A satellite is an ink point inside an amber ring, its name
// beside it; one whose track has expired is grey, and its name says so.

import type { ExpressionSpecification, LayerSpecification } from "maplibre-gl";

/** The basemap's own type: names on the sky need its glyphs (basemap.ts). */
const LABEL_FONT = ["Noto Sans Medium"];

export interface SkyColours {
  ground: string;
  ink: string;
  signal: string;
  trace: string;
  offline: string;
}

/** Over imagery, the same in both themes: the signal colours at their light strength, read over dark ground. */
export const SKY_OVER_IMAGERY: SkyColours = {
  ground: "#08090D",
  ink: "#F4F2EC",
  signal: "#7FD3A1",
  trace: "#F0BE6C",
  offline: "#B4B9C1",
};

/**
 * Where each satellite is above the horizon: a light ground, and its edge.
 * Drawn under the stations, so an area never covers what stands in it.
 */
export function footprintLayers(colours: SkyColours): LayerSpecification[] {
  return [
    {
      id: "footprints",
      type: "fill",
      source: "footprints",
      filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": colours.trace, "fill-opacity": 0.07, "fill-antialias": false },
    },
    {
      id: "footprint-edges",
      type: "line",
      source: "footprints",
      filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": colours.trace, "line-width": 1, "line-opacity": 0.55 },
    },
  ];
}

function lineLayers(colours: SkyColours): LayerSpecification[] {
  return [
    {
      id: "satellite-tracks",
      type: "line",
      source: "satellite-tracks",
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": colours.trace, "line-width": 1.6, "line-dasharray": [2, 2.5] },
    },
    {
      id: "pass-links",
      type: "line",
      source: "pass-links",
      layout: { "line-cap": "round" },
      paint: { "line-color": colours.signal, "line-width": 2 },
    },
  ];
}

function pointLayers(colours: SkyColours): LayerSpecification[] {
  const ring: ExpressionSpecification = ["case", ["get", "expired"], colours.offline, colours.trace];
  const point: ExpressionSpecification = ["case", ["get", "expired"], colours.offline, colours.ink];
  return [
    {
      id: "satellite-rings",
      type: "circle",
      source: "satellites",
      paint: {
        "circle-radius": 9,
        "circle-color": colours.ground,
        "circle-opacity": 0.85,
        "circle-stroke-color": ring,
        "circle-stroke-width": 1.5,
      },
    },
    {
      id: "satellites",
      type: "circle",
      source: "satellites",
      paint: { "circle-radius": 3.5, "circle-color": point },
    },
  ];
}

function nameLayer(colours: SkyColours): LayerSpecification {
  return {
    id: "satellite-names",
    type: "symbol",
    source: "satellites",
    layout: {
      "text-field": ["upcase", ["get", "label"]],
      "text-font": LABEL_FONT,
      "text-size": 11,
      "text-letter-spacing": 0.1,
      "text-offset": [1.2, 0],
      "text-anchor": "left",
      "text-allow-overlap": true,
    },
    paint: { "text-color": colours.ink, "text-halo-color": colours.ground, "text-halo-width": 1.6 },
  };
}

/** The sky's layers, lowest first. Names need the basemap's glyphs, so only with one. */
export function skyLayers(colours: SkyColours, names: boolean): LayerSpecification[] {
  return [
    ...lineLayers(colours),
    ...pointLayers(colours),
    ...(names ? [nameLayer(colours)] : []),
  ];
}
