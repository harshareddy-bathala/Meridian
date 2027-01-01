// The basemap overlay (D-408): read from the platform's manifest, drawn as
// borders and names between the graticule and the stations, and every file it
// asks for on this origin.
import { describe, expect, it } from "vitest";

import { BASEMAP_GLYPHS, BASEMAP_TILES, basemapLayers, decodeBasemap } from "./basemap";
import { buildStyle } from "./mapStyle";
import { COLOURS, EMPTY_STYLE_DATA as DATA } from "./style.test-data";

describe("the basemap's manifest", () => {
  it("is read when it is the schema this build knows", () => {
    expect(
      decodeBasemap({
        schema: "basemap-1",
        build: "20261215",
        max_zoom: 6,
        attribution: "x",
      }),
    ).toEqual({
      build: "20261215",
      maxZoom: 6,
    });
  });

  it("is refused, and the map goes without, when it is anything else", () => {
    for (const value of [
      null,
      "basemap-1",
      { schema: "basemap-2", build: "1", max_zoom: 6 },
      { schema: "basemap-1" },
    ]) {
      expect(decodeBasemap(value)).toBeNull();
    }
  });
});

describe("the layers over the Earth", () => {
  const layers = basemapLayers();

  it("are borders and names, none needing an icon", () => {
    expect(layers.map((layer) => layer.id)).toContain("boundaries_country");
    expect(layers.map((layer) => layer.id)).toContain("places_country");
    for (const layer of layers) {
      expect(layer.type === "symbol" || layer.type === "line").toBe(true);
      if (layer.type === "symbol") {
        expect(layer.layout?.["icon-image"]).toBeUndefined();
      }
    }
  });

  it("draw every name light on a dark halo, to read over imagery", () => {
    for (const layer of layers) {
      if (layer.type === "symbol") {
        expect(layer.paint?.["text-halo-color"]).toBe("rgba(8, 9, 13, 0.85)");
        expect(layer.paint?.["text-halo-width"]).toBe(1.4);
      }
    }
  });
});

describe("a style with the basemap", () => {
  const style = buildStyle(COLOURS, DATA, { projection: "globe", earth: true, basemap: true, ground: "imagery" });

  it("reads its tiles and fonts from this origin", () => {
    expect(style.glyphs).toBe(BASEMAP_GLYPHS);
    expect(style.glyphs?.startsWith("/basemap/")).toBe(true);
    expect(style.sources.basemap).toMatchObject({
      type: "vector",
      url: BASEMAP_TILES,
    });
    expect(BASEMAP_TILES).toBe("pmtiles:///basemap/world.pmtiles");
  });

  it("draws names over the graticule, under every station, and names the satellites on top", () => {
    const ids = style.layers.map((layer) => layer.id);
    const names = ids.indexOf("places_country");
    expect(names).toBeGreaterThan(ids.indexOf("graticule"));
    expect(names).toBeLessThan(ids.indexOf("station-rings"));
    expect(names).toBeLessThan(ids.indexOf("stations"));
    expect(ids.at(-1)).toBe("satellite-names");
  });

  it("is absent, fonts and all, when the platform has none", () => {
    const without = buildStyle(COLOURS, DATA, { projection: "globe", earth: true, basemap: false, ground: "imagery" });
    expect(without.glyphs).toBeUndefined();
    expect(without.sources.basemap).toBeUndefined();
  });
});

describe("the chart", () => {
  const chart = buildStyle(COLOURS, DATA, { projection: "globe", earth: true, basemap: true, ground: "chart" });

  it("draws land and sea from the basemap in the page's colours, and no imagery", () => {
    const ids = chart.layers.map((layer) => layer.id);
    expect(ids.slice(0, 4)).toEqual(["ground", "chart-land", "chart-water", "chart-coast"]);
    expect(chart.sources.earth).toBeUndefined();
    expect(chart.layers[0]?.paint).toEqual({ "background-color": COLOURS.water });
    // The night is on the ground, under every name and mark.
    expect(ids.indexOf("night")).toBe(4);
  });

  it("falls back to the imagery when the platform has no basemap", () => {
    const bare = buildStyle(COLOURS, DATA, { projection: "globe", earth: true, basemap: false, ground: "chart" });
    expect(bare.layers.map((layer) => layer.id)).toContain("earth");
    expect(bare.layers.map((layer) => layer.id)).not.toContain("chart-land");
  });
});
