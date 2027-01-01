// The hooks that hold a MapLibre map for MeridianMap (D-408, D-409): build it
// once, feed it new data without rebuilding it, keep the sky at the present, fit
// it to the fleet once, and turn the globe on the kiosk.

import { useEffect, useRef, useState, type RefObject } from "react";
import type { GeoJSONSource, Map as MapLibreMap, RasterTileSource } from "maplibre-gl";

import type { Station } from "../stations";
import { frameGlobe, MOVE_FASTEST_MS, moveEveryMs, turnGlobe } from "./globeMotion";
import { createEngine, type Engine, type Latest } from "./mapEngine";
import { nightTileUrl } from "./nightTiles";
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
import { stationBounds, stationPoints, stationRings, stationsFacing } from "./stationFeatures";
import { hasWebGL } from "./webgl";

export type MapStatus = "loading" | "ready" | "no-webgl" | "failed";

function reducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function useEngine(container: RefObject<HTMLDivElement | null>, latest: RefObject<Latest>) {
  const engine = useRef<Engine | null>(null);
  const [status, setStatus] = useState<MapStatus>(() => (hasWebGL() ? "loading" : "no-webgl"));
  const [basemap, setBasemap] = useState(false);
  useEffect(() => {
    const node = container.current;
    if (node === null || !hasWebGL()) {
      return;
    }
    let disposed = false;
    createEngine(node, () => latest.current, {
      onReady: (installed) => {
        setBasemap(installed);
        setStatus("ready");
      },
      onFailed: () => {
        setStatus((now) => (now === "ready" ? now : "failed"));
      },
    })
      .then((created) => {
        if (disposed) {
          created.dispose();
        } else {
          engine.current = created;
        }
      })
      .catch(() => {
        if (!disposed) {
          setStatus("failed");
        }
      });
    return () => {
      disposed = true;
      engine.current?.dispose();
      engine.current = null;
    };
  }, [container, latest]);
  return { engine, status, basemap };
}

function setSource(map: MapLibreMap, id: string, collection: GeoJSON.FeatureCollection): void {
  void map.getSource<GeoJSONSource>(id)?.setData(collection);
}

/** Where each satellite is above the horizon, and the links to them. */
function drawAround(map: MapLibreMap, { sky, stations }: Latest, nowMs: number): void {
  setSource(map, "footprints", footprints(sky, nowMs));
  setSource(map, "pass-links", passLinks(sky, stations, nowMs));
}

/** What changes too slowly to see: the line still ahead of each satellite, and the night. */
function drawSlow(map: MapLibreMap, { sky }: Latest, nowMs: number): void {
  setSource(map, "satellite-tracks", satelliteTracks(sky, nowMs));
  setSource(map, "night", nightAt(sky, nowMs));
  const sun = sunOverhead(sky, nowMs);
  const night = map.getSource<RasterTileSource>("earth-night");
  if (sun !== null && night !== undefined) {
    const url = nightTileUrl(sun);
    if (night.tiles[0] !== url) {
      night.setTiles([url]);
    }
  }
}

/** New stations: the same sources, new data. */
export function useStationData(engine: RefObject<Engine | null>, status: MapStatus, stations: Station[]) {
  useEffect(() => {
    const map = engine.current?.map;
    if (map !== undefined && status === "ready") {
      setSource(map, "stations", stationPoints(stations));
      setSource(map, "rings", stationRings(stations));
    }
  }, [engine, status, stations]);
}

/** How often the areas and links around a satellite are drawn again, and the slow things. */
const AROUND_MS = 1000;
const SLOW_MS = 10_000;

/**
 * The sky, kept at the present. Redrawn here on a timer rather than through
 * React, which has nothing to render: only the map's own data changes. A held
 * sky is drawn once, at the instant it is from, and a hidden page not at all.
 */
export function useSky(engine: RefObject<Engine | null>, status: MapStatus, latest: RefObject<Latest>, sky: SkyData) {
  useEffect(() => {
    const map = engine.current?.map;
    if (map === undefined || status !== "ready") {
      return;
    }
    const drawn = { satellites: -Infinity, around: -Infinity, slow: -Infinity };
    const draw = () => {
      const now = skyTime(sky);
      const current = { ...latest.current, sky };
      // Each thing when it is due, and its clock started again.
      const isDue = (what: keyof typeof drawn, everyMs: number) => {
        const due = now - drawn[what] >= everyMs;
        drawn[what] = due ? now : drawn[what];
        return due;
      };
      if (isDue("satellites", reducedMotion() ? AROUND_MS : moveEveryMs(map.getZoom()))) {
        setSource(map, "satellites", satellitePoints(sky, now));
      }
      if (isDue("around", AROUND_MS)) {
        drawAround(map, current, now);
      }
      if (isDue("slow", SLOW_MS)) {
        drawSlow(map, current, now);
      }
    };
    draw();
    if (sky.heldAtMs !== null) {
      return;
    }
    const timer = window.setInterval(() => {
      if (!document.hidden) {
        draw();
      }
    }, MOVE_FASTEST_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [engine, status, latest, sky]);
}

/**
 * The first view, once: a flat map fitted to the fleet, a globe whole in its
 * frame with the fleet facing the reader. Then the reader owns the view.
 */
export function useFirstView(engine: RefObject<Engine | null>, status: MapStatus, stations: Station[], globe: boolean) {
  const done = useRef(false);
  useEffect(() => {
    const map = engine.current?.map;
    const bounds = stationBounds(stations);
    if (map === undefined || status !== "ready" || done.current) {
      return;
    }
    if (globe) {
      done.current = true;
      frameGlobe(map, stationsFacing(stations));
    } else if (bounds !== null) {
      done.current = true;
      map.fitBounds(bounds, { maxZoom: 4, padding: 48, animate: !reducedMotion() });
    }
  }, [engine, status, stations, globe]);
}

/** The kiosk's slow turn while `active`; never for a reader who asked for less motion. */
export function useTurn(engine: RefObject<Engine | null>, status: MapStatus, active: boolean) {
  useEffect(() => {
    const map = engine.current?.map;
    if (map === undefined || status !== "ready" || !active || reducedMotion()) {
      return;
    }
    return turnGlobe(map);
  }, [engine, status, active]);
}
