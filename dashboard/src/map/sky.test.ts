// What the globe draws above the ground (D-409), checked against arithmetic of
// its own: which points are inside a shape is asked of the shape, and answered
// separately from the angle between two directions.
import { describe, expect, it } from "vitest";

import { assignmentBody, tracksBody } from "../fixtures.test-data";
import { decodeAssignment } from "../schedule";
import type { Station } from "../stations";
import { decodeTracks } from "../tracks";
import { cap, greatCircle, horizonRadiusDeg, type LonLat } from "./geometry";
import { globeZoom, moveEveryMs } from "./globeMotion";
import { satelliteLines } from "./mapPopups";
import { buildStyle } from "./mapStyle";
import { fadeDay, nightTileUrl, parseNightTile } from "./nightTiles";
import { EMPTY_SKY, footprints, passLinks, satellitePoints, skyTime, type SkyData } from "./skyFeatures";
import { COLOURS, EMPTY_STYLE_DATA } from "./style.test-data";
import { nightBands, nightShare, sunOverheadAt } from "./sun";

const T0 = Date.parse("2026-11-07T14:00:00Z");
const RAD = Math.PI / 180;

/** The angle between two places, from the haversine: not how geometry.ts does it. */
function apartDeg([lon1, lat1]: LonLat, [lon2, lat2]: LonLat): number {
  const a =
    Math.sin(((lat2 - lat1) * RAD) / 2) ** 2 +
    Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(((lon2 - lon1) * RAD) / 2) ** 2;
  return (2 * Math.asin(Math.sqrt(a))) / RAD;
}

/** Whether a flat ring holds a point, by counting edges to the east of it, or a turn either side. */
function holds(ring: number[][], [lon, lat]: LonLat): boolean {
  return [lon - 360, lon, lon + 360].some((x) => {
    let inside = false;
    ring.forEach(([x1 = 0, y1 = 0], index) => {
      const [x2 = 0, y2 = 0] = ring[(index + 1) % ring.length] ?? [];
      if (y1 > lat !== y2 > lat && x < ((x2 - x1) * (lat - y1)) / (y2 - y1) + x1) {
        inside = !inside;
      }
    });
    return inside;
  });
}

const PLACES: LonLat[] = [-170, -95, -20, 45, 130, 179].flatMap((lon) =>
  [-84, -50, -10, 25, 60, 84].map((lat): LonLat => [lon, lat]),
);

describe("everywhere within an angle of a point", () => {
  it.each([
    ["in the open", [20, 10], 28],
    ["across the antimeridian", [175, -20], 28],
    ["over the north pole", [-60, 81], 28],
    ["over the south pole", [100, -75], 28],
    ["half the Earth, at a solstice", [134, -23.4], 90],
  ] as [string, LonLat, number][])("holds the places it should: %s", (_, centre, radius) => {
    const ring = cap(centre, radius, 360).coordinates[0] ?? [];
    for (const place of PLACES) {
      const apart = apartDeg(centre, place);
      if (Math.abs(apart - radius) > 0.5) {
        expect([place, holds(ring, place)]).toEqual([place, apart < radius]);
      }
    }
  });

  it("is about 28 degrees for a satellite 820 km up, and nothing for one on the ground", () => {
    expect(horizonRadiusDeg(820)).toBeCloseTo(27.6, 1);
    expect(horizonRadiusDeg(0)).toBe(0);
  });
});

describe("a great circle", () => {
  it("is the shortest way, and one line across the antimeridian", () => {
    const line = greatCircle([170, 40], [-150, 40], 10);
    const steps = line.slice(1).map((point, index) => apartDeg(line[index] ?? point, point));
    expect(steps.reduce((sum, one) => sum + one, 0)).toBeCloseTo(apartDeg([170, 40], [-150, 40]), 6);
    expect(line.at(-1)?.[0]).toBeCloseTo(210, 6);
  });
});

describe("the night", () => {
  const sun = { at: T0, latDeg: -16.3, lonDeg: -34 };

  it("follows the Sun west, a quarter of a degree a minute", () => {
    expect(sunOverheadAt(sun, T0 + 4 * 60_000)[0]).toBeCloseTo(-35, 9);
    expect(sunOverheadAt(sun, T0 + 86_400_000)[0]).toBeCloseTo(-34, 9);
  });

  it("is where the Sun is below the horizon, deeper in each band", () => {
    const bands = nightBands(sunOverheadAt(sun, T0)).features;
    expect(bands.map((one) => one.properties.depthDeg)).toEqual([0, 6, 12, 18]);
    for (const band of bands) {
      for (const place of PLACES) {
        const height = 90 - apartDeg([-34, -16.3], place);
        if (Math.abs(height + band.properties.depthDeg) > 0.5) {
          expect(holds(band.geometry.coordinates[0] ?? [], place)).toBe(height < -band.properties.depthDeg);
        }
      }
    }
  });

  it("is not drawn when the platform has not said where the Sun is", () => {
    expect(nightBands(null).features).toEqual([]);
    const style = buildStyle(COLOURS, EMPTY_STYLE_DATA, {
      projection: "globe",
      earth: true,
      basemap: false,
      ground: "imagery",
    });
    expect(style.sources["earth-night"]).toBeUndefined();
  });
});

describe("the night imagery", () => {
  it("is shown by how deep the Sun is: none by day, all of it past nautical dusk", () => {
    expect(nightShare(0.3)).toBe(0);
    expect(nightShare(0)).toBe(0);
    expect(nightShare(Math.sin(-6 * RAD))).toBeCloseTo(0.5, 1);
    expect(nightShare(Math.sin(-12 * RAD))).toBe(1);
    expect(nightShare(-1)).toBe(1);
  });

  it("keeps its address to this origin, and reads it back", () => {
    const url = nightTileUrl([134.6, -23.02]);
    expect(url).toBe("night://135/-23/assets/earth-night/{z}/{x}/{y}.jpg");
    const tile = url.replace("{z}", "1").replace("{x}", "0").replace("{y}", "1");
    expect(parseNightTile(tile)).toEqual({ sun: [135, -23], path: "/assets/earth-night/1/0/1.jpg", z: 1, x: 0, y: 1 });
    expect(parseNightTile("night://1/2/../../etc/passwd")).toBeNull();
    expect(parseNightTile("night://1/2https://example.org/1/0/1.jpg")).toBeNull();
  });

  it("fades out the pixels where it is day and no others", () => {
    const size = 8;
    const pixels = new Uint8ClampedArray(size * size * 4).fill(255);
    // The whole world in one tile, the Sun over 90 E: the west of it in night.
    fadeDay(pixels, size, { sun: [90, 0], path: "", z: 0, x: 0, y: 0 });
    const alpha = Array.from({ length: size }, (_, column) => pixels[(3 * size + column) * 4 + 3]);
    expect(alpha).toEqual([255, 255, 255, 255, 0, 0, 0, 0]);
    expect(pixels[0]).toBe(255);
  });
});

const station: Station = {
  stationId: "st_1",
  name: "Bench",
  operator: "meridian",
  latDeg: 12.97,
  lonDeg: 170,
  altM: 920,
  locationPrecisionDecimals: 2,
  simulated: true,
  liveness: "online",
  lastHeartbeatAt: null,
  registeredAt: "2026-12-01T00:00:00Z",
};

describe("the satellites", () => {
  const pass = decodeAssignment(
    { ...assignmentBody("as_1"), start_at: "2026-11-07T14:00:00Z", end_at: "2026-11-07T14:02:00Z" },
    "as_1",
  );
  const sky: SkyData = { ...EMPTY_SKY, tracks: decodeTracks(tracksBody).satellites, passes: [pass] };

  it("are where the samples put them, with the ground that can see each", () => {
    const [point] = satellitePoints(sky, T0).features;
    expect(point?.geometry.coordinates).toEqual([178, 10]);
    expect(point?.properties).toMatchObject({ label: "Meteor-M2-3", expired: false });
    expect(footprints(sky, T0).features.map((one) => one.geometry.type)).toEqual(["Polygon", "LineString"]);
  });

  it("stay where they were last predicted when the track runs out, and say so", () => {
    const late = T0 + 600_000;
    const [point] = satellitePoints(sky, late).features;
    expect(point?.geometry.coordinates[0]).toBeCloseTo(-174, 9);
    expect(point?.properties).toMatchObject({ label: "Meteor-M2-3, track expired", expired: true });
    expect(footprints(sky, late).features).toEqual([]);
    expect(satelliteLines(sky.tracks[0] ?? expect.fail("no track"), late)[1]).toContain("Track expired");
  });

  it("are joined to a station while a pass is predicted, simulated or not said so", () => {
    const [link] = passLinks(sky, [station], T0 + 60_000).features;
    expect(link?.properties).toEqual({ satelliteId: "norad:57166", stationId: "st_1", simulated: true });
    expect(link?.geometry.coordinates[0]).toEqual([170, 12.97]);
    // The far side of the antimeridian, on the same line.
    expect(link?.geometry.coordinates.at(-1)?.[0]).toBeCloseTo(182, 6);
    expect(passLinks(sky, [station], T0 + 120_000).features).toEqual([]);
  });

  it("are drawn at the moment a kept copy is from, and otherwise now", () => {
    expect(skyTime({ ...sky, heldAtMs: T0 })).toBe(T0);
    expect(Math.abs(skyTime(sky) - Date.now())).toBeLessThan(1000);
  });
});

describe("how often a satellite is drawn again", () => {
  it("is when it has moved a quarter of a pixel, between once and ten times a second", () => {
    // 0.06 degrees a second, and a whole turn is 512 * 2^zoom pixels.
    const movedPx = (zoom: number) => (moveEveryMs(zoom) / 1000) * 0.06 * ((512 * 2 ** zoom) / 360);
    expect(movedPx(globeZoom(580))).toBeCloseTo(0.25, 9);
    expect(movedPx(4)).toBeCloseTo(0.25, 9);
    expect(moveEveryMs(0)).toBe(1000);
    expect(moveEveryMs(8)).toBe(100);
  });
});
