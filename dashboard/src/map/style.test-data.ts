// What the map's style is built from in its tests: a colour that is unlike any
// other for each name, and a map with nothing on it.

import { graticuleCollection } from "./geometry";
import type { MapColours, StyleData } from "./mapStyle";
import { EMPTY_SKY, footprints, nightAt, passLinks, satellitePoints, satelliteTracks } from "./skyFeatures";
import { stationPoints, stationRings } from "./stationFeatures";

export const COLOURS: MapColours = {
  ground: "#000001",
  surface: "#000002",
  rule: "#000003",
  ink: "#000004",
  online: "#000005",
  stale: "#000006",
  offline: "#000007",
  simulated: "#000008",
  signal: "#000009",
  trace: "#00000a",
  land: "#00000b",
  water: "#00000c",
  coast: "#00000d",
  border: "#00000e",
  grid: "#00000f",
  name: "#000010",
  waterName: "#000011",
  night: "#000012",
};

export const EMPTY_STYLE_DATA: StyleData = {
  graticule: graticuleCollection(),
  stations: stationPoints([]),
  rings: stationRings([]),
  sky: {
    night: nightAt(EMPTY_SKY, 0),
    footprints: footprints(EMPTY_SKY, 0),
    "satellite-tracks": satelliteTracks(EMPTY_SKY, 0),
    "pass-links": passLinks(EMPTY_SKY, [], 0),
    satellites: satellitePoints(EMPTY_SKY, 0),
  },
  sun: null,
};
