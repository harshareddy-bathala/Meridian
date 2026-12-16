// Building a MapLibre map for MeridianMap (D-408), kept out of the component so
// each piece is small enough to read.
//
// MapLibre is imported here on first use, so it is a chunk of its own and a
// page without a map never loads it. Its worker is a file the build emits
// beside the page's own (`?url`): the content-security policy allows workers
// from 'self' and nothing else. MapLibre's worker evaluates a string only when
// `importScriptInWorkers` is called, which nothing here does, so the policy
// needs no 'unsafe-eval'.

import type { Map as MapLibreMap, MapLayerMouseEvent, Popup } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

import { livenessLabel, precisionLabel } from "../format";
import { fetchBasemap, type Basemap } from "./basemap";
import type { Station } from "../stations";
import { graticuleCollection } from "./geometry";
import { buildStyle, readColours, type Projection } from "./mapStyle";
import { stationPoints, stationRings } from "./stationFeatures";

/** What the map's handlers read when they fire: always the latest props. */
export interface Latest {
  stations: Station[];
  onSelect: (stationId: string) => void;
  projection: Projection;
}

export interface Engine {
  map: MapLibreMap;
  dispose: () => void;
}

function tooltipFor(station: Station): HTMLElement {
  // Built from text nodes: a station's name is whatever its operator typed.
  const element = document.createElement("div");
  const lines = [
    station.name,
    station.simulated ? "Simulated station" : "Physical station",
    livenessLabel(station.liveness),
    `Location published ${precisionLabel(station.locationPrecisionDecimals)}`,
  ];
  for (const text of lines) {
    element.appendChild(document.createElement("div")).textContent = text;
  }
  return element;
}

function stationUnder(event: MapLayerMouseEvent, latest: () => Latest): Station | undefined {
  const id: unknown = event.features?.[0]?.properties.stationId;
  return latest().stations.find((one) => one.stationId === id);
}

/** Hover names a station; a click selects it, as a row in the list does. */
function attachStationHandlers(map: MapLibreMap, popup: Popup, latest: () => Latest): void {
  map.on("mousemove", "stations", (event) => {
    const station = stationUnder(event, latest);
    if (station === undefined) {
      return;
    }
    map.getCanvas().style.cursor = "pointer";
    popup.setLngLat([station.lonDeg, station.latDeg]).setDOMContent(tooltipFor(station)).addTo(map);
  });
  map.on("mouseleave", "stations", () => {
    map.getCanvas().style.cursor = "";
    popup.remove();
  });
  map.on("click", "stations", (event) => {
    const station = stationUnder(event, latest);
    if (station !== undefined) {
      latest().onSelect(station.stationId);
    }
  });
}

function styleFor(node: HTMLElement, latest: Latest, basemap: Basemap | null) {
  const data = {
    graticule: graticuleCollection(),
    stations: stationPoints(latest.stations),
    rings: stationRings(latest.stations),
  };
  return buildStyle(readColours(node), latest.projection, data, true, basemap !== null);
}

/** Errors that leave a gap in the picture, not a broken map: an Earth tile or the basemap. */
function isGap(message: string): boolean {
  return message.includes("/assets/earth") || message.includes("/basemap/");
}

let protocolAdded = false;

/** MapLibre reads the basemap's one PMTiles file by range through this protocol, once per page. */
async function addPmtilesProtocol(maplibre: typeof import("maplibre-gl")): Promise<void> {
  if (protocolAdded) {
    return;
  }
  const { Protocol } = await import("pmtiles");
  maplibre.addProtocol("pmtiles", new Protocol().tile);
  protocolAdded = true;
}

export interface Callbacks {
  onReady: () => void;
  onFailed: () => void;
}

/** A map in `node`, drawn from `latest()`, restyled when the reader's theme changes. */
export async function createEngine(node: HTMLElement, latest: () => Latest, callbacks: Callbacks): Promise<Engine> {
  const [maplibre, basemap] = await Promise.all([import("maplibre-gl"), fetchBasemap()]);
  maplibre.setWorkerUrl(workerUrl);
  if (basemap !== null) {
    await addPmtilesProtocol(maplibre);
  }
  const scheme = window.matchMedia("(prefers-color-scheme: dark)");
  const map = new maplibre.Map({
    container: node,
    style: styleFor(node, latest(), basemap),
    center: [0, 20],
    zoom: 1,
    attributionControl: { compact: true },
  });
  map.on("load", callbacks.onReady);
  map.on("error", (event) => {
    if (!isGap(event.error.message)) {
      callbacks.onFailed();
    }
  });
  attachStationHandlers(map, new maplibre.Popup({ closeButton: false, closeOnClick: false }), latest);
  const restyle = () => {
    map.setStyle(styleFor(node, latest(), basemap));
  };
  scheme.addEventListener("change", restyle);
  return {
    map,
    dispose: () => {
      scheme.removeEventListener("change", restyle);
      map.remove();
    },
  };
}
