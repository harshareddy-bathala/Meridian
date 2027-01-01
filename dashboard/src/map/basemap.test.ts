// The basemap overlay (D-408): read from the platform's manifest, drawn as
// borders and names between the graticule and the stations, and every file it
// asks for on this origin.
import { describe, expect, it } from "vitest";

import { BASEMAP_GLYPHS, BASEMAP_TILES, basemapLayers, decodeBasemap } from "./basemap";
import { graticuleCollection } from "./geometry";
import { buildStyle, type MapColours } from "./mapStyle";
import { stationPoints, stationRings } from "./stationFeatures";

const COLOURS: MapColours = {
  ground: "#000001",
  surface: "#000002",
  rule: "#000003",
  ink: "#000004",
  online: "#000005",
  stale: "#000006",
  offline: "#000007",
  simulated: "#000008",
};
const DATA = { graticule: graticuleCollection(), stations: stationPoints([]), rings: stationRings([]) };

describe("the basemap's manifest", () => {
  it("is read when it is the schema this build knows", () => {
    expect(decodeBasemap({ schema: "basemap-1", build: "20261215", max_zoom: 6, attribution: "x" })).toEqual({
      build: "20261215",
      maxZoom: 6,
    });
  });

  it("is refused, and the map goes without, when it is anything else", () => {
    for (const value of [null, "basemap-1", { schema: "basemap-2", build: "1", max_zoom: 6 }, { schema: "basemap-1" }]) {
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
  const style = buildStyle(COLOURS, "globe", DATA, true, true);

  it("reads its tiles and fonts from this origin", () => {
    expect(style.glyphs).toBe(BASEMAP_GLYPHS);
    expect(style.glyphs?.startsWith("/basemap/")).toBe(true);
    expect(style.sources.basemap).toMatchObject({ type: "vector", url: BASEMAP_TILES });
    expect(BASEMAP_TILES).toBe("pmtiles:///basemap/world.pmtiles");
  });

  it("draws names over the graticule and under every station", () => {
    const ids = style.layers.map((layer) => layer.id);
    const names = ids.indexOf("places_country");
    expect(names).toBeGreaterThan(ids.indexOf("graticule"));
    expect(names).toBeLessThan(ids.indexOf("station-rings"));
    expect(ids.at(-1)).toBe("stations");
  });

  it("is absent, fonts and all, when the platform has none", () => {
    const without = buildStyle(COLOURS, "globe", DATA, true);
    expect(without.glyphs).toBeUndefined();
    expect(without.sources.basemap).toBeUndefined();
  });
});
