// A satellite by its name, wherever a view shows one. The names are read once
// for the whole dashboard and shared, so no view fetches them for itself.

import { createContext, useContext, type ReactNode } from "react";

import { fetchSatelliteNames, satelliteName, type SatelliteNames } from "./satelliteNames";
import { usePolled } from "./usePolled";

/** The catalogue changes when somebody edits it, so it is asked for rarely. */
const NAMES_REFRESH_MS = 600_000;

const Names = createContext<SatelliteNames>(new Map());

/** Without its names a view still works: it shows the catalogue number. */
export function SatelliteNamesProvider({ children }: { children: ReactNode }) {
  const { value } = usePolled("satellite-names", fetchSatelliteNames, NAMES_REFRESH_MS);
  return <SatelliteNamesFrom names={value ?? new Map()}>{children}</SatelliteNamesFrom>;
}

export function SatelliteNamesFrom({ names, children }: { names: SatelliteNames; children: ReactNode }) {
  return <Names value={names}>{children}</Names>;
}

export function useSatelliteName(): (satelliteId: string) => string {
  const names = useContext(Names);
  return (satelliteId) => satelliteName(names, satelliteId);
}

/** The name, with the catalogue number kept for a reader who wants it. */
export function SatelliteName({ id }: { id: string }) {
  const name = useSatelliteName()(id);
  return name === id ? <span className="mono">{id}</span> : <span title={id}>{name}</span>;
}
