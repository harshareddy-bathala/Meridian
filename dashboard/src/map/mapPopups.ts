// What the map says when a reader points at it (D-408, D-409): a station by
// its name, a satellite by its name and that its position is a prediction. The
// view's own table says the same for a reader who points at nothing.

import type { Map as MapLibreMap, MapLayerMouseEvent, Popup } from "maplibre-gl";

import { livenessLabel, precisionLabel } from "../format";
import type { Station } from "../stations";
import { STALE_ORBIT_DAYS } from "../stationSchedule";
import { describeOrbitAge, type SatelliteTrack } from "../tracks";
import type { Latest } from "./mapEngine";
import { placeOf, skyTime } from "./skyFeatures";

/** Built from text nodes: a station's name is whatever its operator typed. */
function linesElement(lines: string[]): HTMLElement {
  const element = document.createElement("div");
  for (const text of lines) {
    element.appendChild(document.createElement("div")).textContent = text;
  }
  return element;
}

function stationLines(station: Station): string[] {
  return [
    station.name,
    station.simulated ? "Simulated station" : "Physical station",
    livenessLabel(station.liveness),
    `Location published ${precisionLabel(station.locationPrecisionDecimals)}`,
  ];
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
    popup.setLngLat([station.lonDeg, station.latDeg]).setDOMContent(linesElement(stationLines(station))).addTo(map);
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

/** What is said of a satellite: where it was predicted to be, from what, and how high. */
export function satelliteLines(one: SatelliteTrack, nowMs: number): string[] {
  const at = placeOf(one, nowMs);
  const height = at === null ? "" : `, ${String(Math.round(at.place.altKm))} km up`;
  return [
    one.name,
    at?.expired === true ? "Track expired: this is the last predicted position" : `Predicted position${height}`,
    describeOrbitAge(one.elementSetAgeS, STALE_ORBIT_DAYS),
    one.isActive ? "Expected to be transmitting" : "Believed silent",
  ];
}

function satelliteUnder(event: MapLayerMouseEvent, latest: () => Latest) {
  const feature = event.features?.[0];
  const id: unknown = feature?.properties.satelliteId;
  const track = latest().sky.tracks.find((one) => one.satelliteId === id);
  if (track === undefined || feature?.geometry.type !== "Point") {
    return null;
  }
  const [lon = 0, lat = 0] = feature.geometry.coordinates;
  return { track, lon, lat };
}

/** Hover names a satellite and says its position is a prediction. */
function attachSatelliteHandlers(map: MapLibreMap, popup: Popup, latest: () => Latest): void {
  map.on("mousemove", "satellites", (event) => {
    const under = satelliteUnder(event, latest);
    if (under === null) {
      return;
    }
    const { track, lon, lat } = under;
    popup.setLngLat([lon, lat]).setDOMContent(linesElement(satelliteLines(track, skyTime(latest().sky)))).addTo(map);
  });
  map.on("mouseleave", "satellites", () => {
    popup.remove();
  });
}

export function attachPopups(map: MapLibreMap, popup: Popup, latest: () => Latest): void {
  attachStationHandlers(map, popup, latest);
  attachSatelliteHandlers(map, popup, latest);
}
