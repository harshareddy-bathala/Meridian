import { describe, expect, it } from "vitest";

import { decodeSession, decodeStation, isSignedOut, OWNER_ROOT, ownerRequest, type OwnerFetch } from "./owner";

function recorder(status: number, body: unknown): { calls: [string, RequestInit][]; fetcher: OwnerFetch } {
  const calls: [string, RequestInit][] = [];
  const fetcher: OwnerFetch = (url, init) => {
    calls.push([url, init]);
    return Promise.resolve(
      status === 204 ? new Response(null, { status }) : new Response(JSON.stringify(body), { status }),
    );
  };
  return { calls, fetcher };
}

describe("ownerRequest", () => {
  it("sends a read without the owner header, never cached, same origin", async () => {
    const { calls, fetcher } = recorder(200, { station_id: "st_1", expires_at: "2026-12-15T18:00:00Z" });

    await ownerRequest(fetcher, "/session");

    const [url, init] = calls[0] ?? ["", {}];
    expect(url).toBe(`${OWNER_ROOT}/session`);
    expect(init.headers).toEqual({});
    expect(init.cache).toBe("no-store");
    expect(init.credentials).toBe("same-origin");
  });

  it("marks every change with the owner header, sign-out included", async () => {
    const { calls, fetcher } = recorder(204, null);

    await ownerRequest(fetcher, "/session", { method: "DELETE" });
    await ownerRequest(fetcher, "/station/maintenance", { method: "POST", body: { starts_at: "a", ends_at: "b" } });

    for (const [, init] of calls) {
      expect(init.headers).toMatchObject({ "X-Meridian-Owner": "1" });
    }
    expect(calls[1]?.[1].body).toBe('{"starts_at":"a","ends_at":"b"}');
  });

  it("turns a refusal into its own words, and a 401 into signed out", async () => {
    const { fetcher } = recorder(401, { error: "unauthorized", message: "Sign in again." });

    const refused = ownerRequest(fetcher, "/station");

    await expect(refused).rejects.toThrow("Sign in again.");
    expect(isSignedOut(await refused.catch((error: unknown) => error))).toBe(true);
  });
});

describe("decoders", () => {
  it("reads a station at full precision, with no heartbeat yet", () => {
    const station = decodeStation({
      station_id: "st_1",
      name: "Roof",
      operator: "me",
      lat_deg: 12.971234,
      lon_deg: 77.591234,
      alt_m: 920,
      location_precision_decimals: 2,
      simulated: false,
      registered_at: "2026-12-01T00:00:00Z",
      last_heartbeat_at: null,
      latest_heartbeat: null,
    });

    expect(station.latDeg).toBe(12.971234);
    expect(station.latestHeartbeat).toBeNull();
  });

  it("names the field a session is missing", () => {
    expect(() => decodeSession({ station_id: "st_1" })).toThrow("session.expires_at");
  });
});
