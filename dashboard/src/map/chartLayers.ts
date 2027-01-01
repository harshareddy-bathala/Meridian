// The chart (D-409): the Earth drawn as the site draws it, in ink on paper.
// Land and sea are the basemap's own polygons, a coastline is the land's edge
// in ink, and the sea is a shade cooler than the paper. Every colour is a page
// token (design.css), so the chart follows the reader's theme.

import type { LayerSpecification } from "maplibre-gl";

export interface ChartColours {
  land: string;
  water: string;
  coast: string;
}

/** Land, lakes and the coastline, under the graticule. */
export function chartGround(colours: ChartColours): LayerSpecification[] {
  return [
    {
      id: "chart-land",
      type: "fill",
      source: "basemap",
      "source-layer": "earth",
      paint: { "fill-color": colours.land },
    },
    {
      id: "chart-water",
      type: "fill",
      source: "basemap",
      "source-layer": "water",
      paint: { "fill-color": colours.water },
    },
    {
      id: "chart-coast",
      type: "line",
      source: "basemap",
      "source-layer": "earth",
      paint: {
        "line-color": colours.coast,
        "line-width": ["interpolate", ["linear"], ["zoom"], 0, 0.5, 4, 0.9, 8, 1.3],
      },
    },
  ];
}
