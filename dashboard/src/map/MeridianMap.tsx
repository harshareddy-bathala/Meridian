// The dashboard's map (D-408): one engine, MapLibre GL, for the globe and the
// flat map, replacing Leaflet view by view.
//
// Everything drawn comes from this origin: the Earth tiles under /assets/earth/
// and the GeoJSON the page builds from the public API. Where WebGL is missing
// the map says so, and the view's own list, which every map view has, carries
// the same facts. mapEngine.ts builds the map; this file only holds it.

import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import type { GeoJSONSource } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

import type { Station } from "../stations";
import { createEngine, type Engine, type Latest } from "./mapEngine";
import type { Projection } from "./mapStyle";
import { stationBounds, stationPoints, stationRings } from "./stationFeatures";
import { hasWebGL } from "./webgl";

export type MapStatus = "loading" | "ready" | "no-webgl" | "failed";

interface Props {
  stations: Station[];
  onSelect: (stationId: string) => void;
  /** What the region is called for a screen reader. */
  label: string;
  /** The projection the map opens with; the reader can switch it. */
  initialProjection?: Projection;
  /** A sentence under the map. */
  caption?: ReactNode;
}

/** What the map says in place of itself, by status; nothing while it works. */
export const MAP_NOTES: Partial<Record<MapStatus, string>> = {
  "no-webgl": "This browser cannot draw the map: it needs WebGL. The list below has every station.",
  failed: "The map could not be drawn. The list below has every station.",
};

function reducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function useEngine(container: RefObject<HTMLDivElement | null>, latest: RefObject<Latest>) {
  const engine = useRef<Engine | null>(null);
  const [status, setStatus] = useState<MapStatus>(() => (hasWebGL() ? "loading" : "no-webgl"));
  useEffect(() => {
    const node = container.current;
    if (node === null || !hasWebGL()) {
      return;
    }
    let disposed = false;
    createEngine(node, () => latest.current, {
      onReady: () => {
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
  return { engine, status };
}

export function MeridianMap({ stations, onSelect, label, initialProjection = "mercator", caption }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [projection, setProjection] = useState<Projection>(initialProjection);
  // Through a ref, so new props reach the map's handlers without rebuilding it.
  const latest = useRef<Latest>({ stations, onSelect, projection });
  useEffect(() => {
    latest.current = { stations, onSelect, projection };
  }, [stations, onSelect, projection]);
  const { engine, status } = useEngine(container, latest);
  const fitted = useRef(false);

  // New stations: the same sources, new data. Fitted once; then the reader owns the view.
  useEffect(() => {
    const map = engine.current?.map;
    if (map === undefined || status !== "ready") {
      return;
    }
    void map.getSource<GeoJSONSource>("stations")?.setData(stationPoints(stations));
    void map.getSource<GeoJSONSource>("rings")?.setData(stationRings(stations));
    const bounds = stationBounds(stations);
    if (!fitted.current && bounds !== null) {
      fitted.current = true;
      map.fitBounds(bounds, { maxZoom: 4, padding: 48, animate: !reducedMotion() });
    }
  }, [engine, stations, status]);

  useEffect(() => {
    engine.current?.map.setProjection({ type: projection });
  }, [engine, projection]);

  const note = MAP_NOTES[status];
  return (
    <figure className="meridian-map">
      {status !== "no-webgl" && (
        <>
          <ProjectionSwitch projection={projection} onChange={setProjection} />
          <div ref={container} className="meridian-map-canvas" role="region" aria-label={label} />
        </>
      )}
      {(note ?? caption) !== undefined && <figcaption className="dim">{note ?? caption}</figcaption>}
    </figure>
  );
}

function ProjectionSwitch({ projection, onChange }: { projection: Projection; onChange: (next: Projection) => void }) {
  return (
    <div className="meridian-map-tools" role="group" aria-label="Map projection">
      {(["globe", "mercator"] as const).map((one) => (
        <button
          key={one}
          type="button"
          aria-pressed={projection === one}
          onClick={() => {
            onChange(one);
          }}
        >
          {one === "globe" ? "Globe" : "Flat"}
        </button>
      ))}
    </div>
  );
}
