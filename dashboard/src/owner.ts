// The owner surface (D-381–D-385): sign in with a key, read your own station in
// full, and declare when it will be away.
//
// The session is an HttpOnly cookie, so nothing here ever sees it: the browser
// sends it with every same-origin request and this code cannot read or leak it.
// Every change carries `X-Meridian-Owner: 1`, which a form on another site
// cannot send (D-382). The key is sent once, in the sign-in body, and is kept
// nowhere: not in state after the request, not in the fragment, not in storage.

import { asNullableString, asNumber, asObject, asString, DecodeError, type Fields } from "./decode";

export const OWNER_ROOT = "/owner/v1";
const OWNER_HEADER = { "X-Meridian-Owner": "1" };

export type OwnerFetch = (url: string, init: RequestInit) => Promise<Response>;

export interface OwnerSession {
  stationId: string;
  expiresAt: string;
}

export interface OwnerHeartbeat {
  receivedAt: string;
  state: string;
  listeningSatelliteId: string | null;
  listeningFreqHz: number | null;
  clockOffsetS: number | null;
}

export interface OwnerStation {
  stationId: string;
  name: string;
  latDeg: number;
  lonDeg: number;
  altM: number;
  locationPrecisionDecimals: number;
  simulated: boolean;
  lastHeartbeatAt: string | null;
  latestHeartbeat: OwnerHeartbeat | null;
}

export interface OwnerAssignment {
  assignmentId: string;
  satelliteId: string;
  startAt: string;
  endAt: string;
  centreFreqHz: number;
  decision: string;
  reason: string;
  state: string;
  simulated: boolean;
}

export interface OwnerWindow {
  id: number;
  startsAt: string;
  endsAt: string;
}

/** A refusal from the owner surface: its status, and its words. */
export class OwnerRefusal extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "OwnerRefusal";
  }
}

function asNullableNumber(fields: Fields, key: string, path: string): number | null {
  return fields[key] === null ? null : asNumber(fields, key, path);
}

function asList(value: unknown, path: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new DecodeError(path, "an array");
  }
  return value;
}

export function decodeSession(body: unknown): OwnerSession {
  const fields = asObject(body, "session");
  return { stationId: asString(fields, "station_id", "session"), expiresAt: asString(fields, "expires_at", "session") };
}

function decodeHeartbeat(value: unknown, path: string): OwnerHeartbeat | null {
  if (value === null) {
    return null;
  }
  const fields = asObject(value, path);
  return {
    receivedAt: asString(fields, "received_at", path),
    state: asString(fields, "state", path),
    listeningSatelliteId: asNullableString(fields, "listening_satellite_id", path),
    listeningFreqHz: asNullableNumber(fields, "listening_freq_hz", path),
    clockOffsetS: asNullableNumber(fields, "clock_offset_s", path),
  };
}

export function decodeStation(body: unknown): OwnerStation {
  const path = "station";
  const fields = asObject(body, path);
  const simulated = fields.simulated;
  if (typeof simulated !== "boolean") {
    throw new DecodeError(`${path}.simulated`, "a boolean");
  }
  return {
    stationId: asString(fields, "station_id", path),
    name: asString(fields, "name", path),
    latDeg: asNumber(fields, "lat_deg", path),
    lonDeg: asNumber(fields, "lon_deg", path),
    altM: asNumber(fields, "alt_m", path),
    locationPrecisionDecimals: asNumber(fields, "location_precision_decimals", path),
    simulated,
    lastHeartbeatAt: asNullableString(fields, "last_heartbeat_at", path),
    latestHeartbeat: decodeHeartbeat(fields.latest_heartbeat, `${path}.latest_heartbeat`),
  };
}

export function decodeAssignments(body: unknown): OwnerAssignment[] {
  return asList(body, "assignments").map((one, index) => {
    const path = `assignments[${String(index)}]`;
    const fields = asObject(one, path);
    return {
      assignmentId: asString(fields, "assignment_id", path),
      satelliteId: asString(fields, "satellite_id", path),
      startAt: asString(fields, "start_at", path),
      endAt: asString(fields, "end_at", path),
      centreFreqHz: asNumber(fields, "centre_freq_hz", path),
      decision: asString(fields, "decision", path),
      reason: asString(fields, "reason", path),
      state: asString(fields, "state", path),
      simulated: fields.simulated === true,
    };
  });
}

export function decodeWindows(body: unknown): OwnerWindow[] {
  return asList(body, "windows").map((one, index) => decodeWindow(one, `windows[${String(index)}]`));
}

function decodeWindow(value: unknown, path: string): OwnerWindow {
  const fields = asObject(value, path);
  return {
    id: asNumber(fields, "id", path),
    startsAt: asString(fields, "starts_at", path),
    endsAt: asString(fields, "ends_at", path),
  };
}

/** The fetch options for one owner request: same origin, never cached. */
function requestInit(method: "GET" | "POST" | "DELETE", body: unknown): RequestInit {
  const headers: Record<string, string> = method === "GET" ? {} : { ...OWNER_HEADER };
  const init: RequestInit = { method, headers, credentials: "same-origin", cache: "no-store" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  return init;
}

/** The refusal's own words, or its status when it carried none. */
function refusalOf(status: number, body: unknown): OwnerRefusal {
  const words = typeof body === "object" && body !== null && "message" in body ? String(body.message) : null;
  return new OwnerRefusal(status, words ?? `HTTP ${String(status)}`);
}

/** One owner request, with the owner header on every change (D-382). */
export async function ownerRequest(
  fetcher: OwnerFetch,
  path: string,
  options: { method?: "GET" | "POST" | "DELETE"; body?: unknown } = {},
): Promise<unknown> {
  const response = await fetcher(`${OWNER_ROOT}${path}`, requestInit(options.method ?? "GET", options.body));
  if (response.status === 204) {
    return null;
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw refusalOf(response.status, body);
  }
  return body;
}

/** Whether an error means "not signed in", which the page answers with the form. */
export function isSignedOut(error: unknown): boolean {
  return error instanceof OwnerRefusal && error.status === 401;
}
