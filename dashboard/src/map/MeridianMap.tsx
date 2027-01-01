// The dashboard's map (D-408, D-409): one engine, MapLibre GL, for the globe
// and the flat map, and for the chart and the imagery.
//
// Everything drawn comes from this origin: the Earth tiles under /assets/earth/,
// the basemap under /basemap/, and the GeoJSON the page builds from the public
// API. Where WebGL is missing the map says so, and the view's own list, which
// every map view has, carries the same facts. mapEngine.ts builds the map and
// useMapEngine.ts holds it; this file is what the reader sees around it.

import { useEffect, useRef, useState, type ReactNode } from "react";
import "maplibre-gl/dist/maplibre-gl.css";

import type { Station } from "../stations";
import type { Latest } from "./mapEngine";
import type { Ground, Projection } from "./mapStyle";
import { EMPTY_SKY, type SkyData } from "./skyFeatures";
import { useEngine, useFirstView, useSky, useStationData, useTurn, type MapStatus } from "./useMapEngine";

export type { MapStatus } from "./useMapEngine";

interface Props {
  stations: Station[];
  onSelect: (stationId: string) => void;
  /** What the region is called for a screen reader. */
  label: string;
  /** The projection the map opens with; the reader can switch it. */
  initialProjection?: Projection;
  /** A sentence under the map. */
  caption?: ReactNode | undefined;
  /** Satellites, their tracks and the passes under way, when the view has them. */
  sky?: SkyData;
  /** Turn the globe slowly while this holds: the kiosk's, until somebody touches it. */
  turning?: boolean;
}

/** What the map says in place of itself, by status; nothing while it works. */
export const MAP_NOTES: Partial<Record<MapStatus, string>> = {
  "no-webgl": "This browser cannot draw the map: it needs WebGL. The table below has what it would show.",
  failed: "The map could not be drawn. The table below has what it would show.",
};

interface Choice<T extends string> {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (next: T) => void;
}

function Segmented<T extends string>({ label, value, options, onChange }: Choice<T>) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([one, text]) => (
        <button
          key={one}
          type="button"
          aria-pressed={value === one}
          onClick={() => {
            onChange(one);
          }}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

const PROJECTIONS = [
  ["globe", "Globe"],
  ["mercator", "Flat"],
] as const;

const GROUNDS = [
  ["chart", "Chart"],
  ["imagery", "Imagery"],
] as const;

/** What each mark on the map means, in words beside it. */
function Legend({ sky, night }: { sky: boolean; night: boolean }) {
  return (
    <ul className="map-legend" aria-label="Key">
      {sky && (
        <>
          <li>
            <span className="key key-track" aria-hidden="true" /> Predicted track, next 90 minutes
          </li>
          <li>
            <span className="key key-footprint" aria-hidden="true" /> Satellite above the horizon
          </li>
          <li>
            <span className="key key-link" aria-hidden="true" /> Pass under way, predicted
          </li>
          {night && (
            <li>
              <span className="key key-night" aria-hidden="true" /> Night
            </li>
          )}
        </>
      )}
      <li>
        <span className="key key-station" aria-hidden="true" /> Station
      </li>
      <li>
        <span className="key key-simulated" aria-hidden="true" /> Simulated station
      </li>
    </ul>
  );
}

/** The map's own state: what the reader chose, and the map that draws it. */
function useMeridianMap(props: Props) {
  const { stations, onSelect, sky = EMPTY_SKY } = props;
  const initialProjection = props.initialProjection ?? "mercator";
  const container = useRef<HTMLDivElement>(null);
  const [projection, setProjection] = useState<Projection>(initialProjection);
  const [ground, setGround] = useState<Ground>("chart");
  // Through a ref, so new props reach the map's handlers without rebuilding it.
  const latest = useRef<Latest>({ stations, onSelect, projection, sky, ground });
  useEffect(() => {
    latest.current = { stations, onSelect, projection, sky, ground };
  }, [stations, onSelect, projection, sky, ground]);
  const { engine, status, basemap } = useEngine(container, latest);
  useStationData(engine, status, stations);
  useSky(engine, status, latest, sky);
  useFirstView(engine, status, stations, initialProjection === "globe");
  useTurn(engine, status, props.turning === true && projection === "globe");
  useEffect(() => {
    engine.current?.map.setProjection({ type: projection });
  }, [engine, projection]);
  useEffect(() => {
    engine.current?.restyle();
  }, [engine, ground]);
  return { container, status, basemap, projection, setProjection, ground, setGround, sky };
}

export function MeridianMap(props: Props) {
  const { container, status, basemap, projection, setProjection, ground, setGround, sky } = useMeridianMap(props);
  const note = MAP_NOTES[status] ?? props.caption;
  return (
    <figure className="meridian-map">
      {status !== "no-webgl" && (
        <div className="meridian-map-frame">
          <div className="meridian-map-tools">
            <Segmented label="Projection" value={projection} options={PROJECTIONS} onChange={setProjection} />
            {basemap && <Segmented label="Earth" value={ground} options={GROUNDS} onChange={setGround} />}
          </div>
          <div ref={container} className="meridian-map-canvas" role="region" aria-label={props.label} />
        </div>
      )}
      {status === "ready" && <Legend sky={sky !== EMPTY_SKY} night={sky.sun !== null} />}
      {note !== undefined && <figcaption className="dim">{note}</figcaption>}
    </figure>
  );
}
