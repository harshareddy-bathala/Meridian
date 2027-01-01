// Building a MapLibre map for MeridianMap (D-408), kept out of the component so
// each piece is small enough to read.
//
// MapLibre is imported here on first use, so it is a chunk of its own and a
// page without a map never loads it. Its worker is a file the build emits
// beside the page's own (`?url`): the content-security policy allows workers
// from 'self' and nothing else. MapLibre's worker evaluates a string only when
// `importScriptInWorkers` is called, which nothing here does, so the policy
// needs no 'unsafe-eval'.

import type { Map as MapLibreMap } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

import { fetchBasemap, type Basemap } from "./basemap";
import type { Station } from "../stations";
import { THEME_EVENT } from "../theme";
import { graticuleCollection } from "./geometry";
import { attachPopups } from "./mapPopups";
import { buildStyle, readColours, type Ground, type Projection, type StyleData } from "./mapStyle";
import { loadNightTile, NIGHT_PROTOCOL } from "./nightTiles";
import {
  footprints,
  nightAt,
  passLinks,
  satellitePoints,
  satelliteTracks,
  skyTime,
  sunOverhead,
  type SkyData,
} from "./skyFeatures";
import { stationPoints, stationRings } from "./stationFeatures";

/** What the map's handlers read when they fire: always the latest props. */
export interface Latest {
  stations: Station[];
  onSelect: (stationId: string) => void;
  projection: Projection;
  sky: SkyData;
  ground: Ground;
}

export interface Engine {
  map: MapLibreMap;
  /** Draw the map again from `latest()`: after the reader changes its ground. */
  restyle: () => void;
  dispose: () => void;
}

function styleFor(node: HTMLElement, latest: Latest, basemap: Basemap | null) {
  const { sky, stations } = latest;
  const now = skyTime(sky);
  const data: StyleData = {
    graticule: graticuleCollection(),
    stations: stationPoints(stations),
    rings: stationRings(stations),
    sky: {
      night: nightAt(sky, now),
      footprints: footprints(sky, now),
      "satellite-tracks": satelliteTracks(sky, now),
      "pass-links": passLinks(sky, stations, now),
      satellites: satellitePoints(sky, now),
    },
    sun: sunOverhead(sky, now),
  };
  return buildStyle(readColours(node), data, {
    projection: latest.projection,
    earth: true,
    basemap: basemap !== null,
    ground: latest.ground,
  });
}

/** Errors that leave a gap in the picture, not a broken map: an Earth tile or the basemap. */
function isGap(message: string): boolean {
  return message.includes("/assets/earth") || message.includes("/basemap/");
}

let pmtilesAdded = false;

/** MapLibre reads the basemap's one PMTiles file by range through this protocol, once per page. */
async function addPmtilesProtocol(maplibre: typeof import("maplibre-gl")): Promise<void> {
  if (pmtilesAdded) {
    return;
  }
  const { Protocol } = await import("pmtiles");
  maplibre.addProtocol("pmtiles", new Protocol().tile);
  pmtilesAdded = true;
}

export interface Callbacks {
  /** The map has drawn; whether the platform has a basemap, which a chart needs. */
  onReady: (basemap: boolean) => void;
  onFailed: () => void;
}

/** A map in `node`, drawn from `latest()`, redrawn when the reader switches theme. */
export async function createEngine(node: HTMLElement, latest: () => Latest, callbacks: Callbacks): Promise<Engine> {
  const [maplibre, basemap] = await Promise.all([import("maplibre-gl"), fetchBasemap()]);
  maplibre.setWorkerUrl(workerUrl);
  maplibre.addProtocol(NIGHT_PROTOCOL, loadNightTile);
  if (basemap !== null) {
    await addPmtilesProtocol(maplibre);
  }
  const map = new maplibre.Map({
    container: node,
    style: styleFor(node, latest(), basemap),
    center: [0, 20],
    zoom: 1,
    // One world: a station near the edge of the flat map is drawn once, not twice.
    renderWorldCopies: false,
    // Names appear at once: a fade would redraw the whole map for a third of a
    // second after every move of a satellite.
    fadeDuration: 0,
    attributionControl: { compact: true },
  });
  map.on("load", () => {
    callbacks.onReady(basemap !== null);
  });
  map.on("error", (event) => {
    if (!isGap(event.error.message)) {
      callbacks.onFailed();
    }
  });
  attachPopups(map, new maplibre.Popup({ closeButton: false, closeOnClick: false }), latest);
  const restyle = () => {
    map.setStyle(styleFor(node, latest(), basemap));
  };
  // The reader's theme switch (theme.ts): the style's colours are the page's.
  document.addEventListener(THEME_EVENT, restyle);
  return {
    map,
    restyle,
    dispose: () => {
      document.removeEventListener(THEME_EVENT, restyle);
      map.remove();
    },
  };
}
