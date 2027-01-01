// The map's pure parts (D-408): the precision ring, the station features and
// the style. MapLibre itself is not loaded here; it needs a browser and WebGL.
import { describe, expect, it } from "vitest";

import type { Station } from "../stations";
import { circle, graticuleCollection, precisionRadiusKm } from "./geometry";
import { buildStyle, EARTH_TILES, type MapColours } from "./mapStyle";
import { stationBounds, stationPoints, stationRings } from "./stationFeatures";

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

function station(overrides: Partial<Station> = {}): Station {
  return {
    stationId: "st_1",
    name: "Bench",
    operator: "meridian",
    latDeg: 12.97,
    lonDeg: 77.59,
    altM: 920,
    locationPrecisionDecimals: 2,
    simulated: true,
    liveness: "online",
    lastHeartbeatAt: null,
    registeredAt: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

/** Great-circle distance in km, for checking the ring's radius. */
function distanceKm(from: number[], to: number[] | undefined): number {
  const [lon1 = NaN, lat1 = NaN] = from;
  const [lon2 = NaN, lat2 = NaN] = to ?? [];
  const rad = Math.PI / 180;
  const a =
    Math.sin(((lat2 - lat1) * rad) / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.sqrt(a));
}

describe("a station's precision ring", () => {
  it("is half the published cell's diagonal: about 0.79 km at two decimals", () => {
    expect(precisionRadiusKm(2)).toBeCloseTo(0.787, 3);
    expect(precisionRadiusKm(1)).toBeCloseTo(7.87, 2);
  });

  it("is closed, and every point is that far from the centre", () => {
    const ring = circle(77.59, 12.97, 7.87).coordinates[0] ?? [];
    expect(ring).toHaveLength(65);
    expect(ring[0]).toEqual(ring[ring.length - 1]);
    for (const point of ring) {
      expect(distanceKm([77.59, 12.97], point)).toBeCloseTo(7.87, 6);
    }
  });

  it("stays one ring across the antimeridian", () => {
    const ring = circle(179.99, 0, 50).coordinates[0] ?? [];
    expect(ring).toHaveLength(65);
    for (const [lon] of ring) {
      expect(lon).toBeGreaterThanOrEqual(-180);
      expect(lon).toBeLessThan(180);
    }
  });
});

describe("stations as features", () => {
  it("are points at the published position, carrying whether they are simulated", () => {
    const [feature] = stationPoints([station()]).features;
    expect(feature?.geometry.coordinates).toEqual([77.59, 12.97]);
    expect(feature?.properties).toEqual({ stationId: "st_1", name: "Bench", simulated: true, liveness: "online" });
  });

  it("carry a ring as wide as their precision", () => {
    const [ring] = stationRings([station({ locationPrecisionDecimals: 1 })]).features;
    const first = ring?.geometry.coordinates[0]?.[0];
    expect(distanceKm([77.59, 12.97], first)).toBeCloseTo(precisionRadiusKm(1), 6);
  });

  it("are bounded west, south, east, north, and none have no bounds", () => {
    const stations = [station(), station({ stationId: "st_2", latDeg: -33.9, lonDeg: 18.4 })];
    expect(stationBounds(stations)).toEqual([18.4, -33.9, 77.59, 12.97]);
    expect(stationBounds([])).toBeNull();
  });
});

describe("the map's style", () => {
  const data = { graticule: graticuleCollection(), stations: stationPoints([]), rings: stationRings([]) };

  it("asks for nothing but this origin", () => {
    const text = JSON.stringify(buildStyle(COLOURS, "globe", data, true));
    expect(text).not.toMatch(/https?:\/\//);
    expect(text).toContain(EARTH_TILES);
  });

  it("draws the ground, the Earth, the graticule, the rings, the halos and the stations, in order", () => {
    const style = buildStyle(COLOURS, "mercator", data, true);
    expect(style.layers.map((layer) => layer.id)).toEqual([
      "ground",
      "earth",
      "graticule",
      "station-rings",
      "station-ring-edges",
      "station-halos",
      "stations",
    ]);
    expect(style.projection).toEqual({ type: "mercator" });
  });

  it("without the Earth, draws the graticule at full strength on the ground", () => {
    const style = buildStyle(COLOURS, "globe", data, false);
    expect(style.sources.earth).toBeUndefined();
    const graticule = style.layers.find((layer) => layer.id === "graticule");
    expect(graticule?.paint).toMatchObject({ "line-opacity": 1 });
  });

  it("draws a simulated station hollow, so the difference survives greyscale", () => {
    const stations = buildStyle(COLOURS, "globe", data, true).layers.find((layer) => layer.id === "stations");
    expect(stations?.paint).toMatchObject({
      "circle-opacity": ["case", ["==", ["get", "liveness"], "never_seen"], 0, ["get", "simulated"], 0.1, 0.6],
    });
  });
});
