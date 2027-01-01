// What each satellite is called, so a view says Meteor-M2-3 and not the
// catalogue number the platform keys it by.

import { decodeItems, getJson, type Fetcher } from "./api";
import { asObject, asString } from "./decode";

export type SatelliteNames = ReadonlyMap<string, string>;

const PAGE_LIMIT = 200;

/** The catalogue is a few satellites; this only bounds a cursor that never ends. */
const MAX_PAGES = 10;

function decodeName(value: unknown, path: string): [string, string] {
  const fields = asObject(value, path);
  return [asString(fields, "satellite_id", path), asString(fields, "name", path)];
}

export async function fetchSatelliteNames(fetcher: Fetcher, signal: AbortSignal): Promise<SatelliteNames> {
  const names = new Map<string, string>();
  let cursor: string | null = null;
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const query = new URLSearchParams({ limit: String(PAGE_LIMIT) });
    if (cursor !== null) {
      query.set("cursor", cursor);
    }
    const body = await getJson(fetcher, `/api/v1/satellites?${query.toString()}`, "the satellite names", signal);
    const held = decodeItems(body, decodeName);
    held.items.forEach(([satelliteId, name]) => names.set(satelliteId, name));
    cursor = held.nextCursor;
    if (cursor === null) {
      return names;
    }
  }
  throw new Error(`the satellite catalogue did not end after ${String(MAX_PAGES)} pages`);
}

/** The satellite's name, or its catalogue number until the names have loaded. */
export function satelliteName(names: SatelliteNames, satelliteId: string): string {
  return names.get(satelliteId) ?? satelliteId;
}
