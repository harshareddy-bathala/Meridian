// The front keeps a copy under the exact path and query a browser asked for
// (D-282), and deploy/tools/front_warm.py asks for each route in
// deploy/front/snapshot-routes.txt so every view has one (D-283). A route the
// dashboard builds differently from that file is a view warmed under a key no
// visitor will ask for, and found empty in the outage it was warmed for. So the
// dashboard's own fetch functions are run here and their requests compared
// with the file, both ways.
//
// A new fetch function the dashboard calls belongs in `requests` below, and its
// route in the file.
import { describe, expect, it } from "vitest";

import routesFile from "../../deploy/front/snapshot-routes.txt?raw";
import type { Fetcher } from "./api";
import { fetchAggregates } from "./aggregates";
import { fetchApiReference } from "./apiReference";
import { fetchAreas } from "./areas";
import { fetchConditions } from "./conditions";
import { fetchCriteria } from "./criteria";
import { fetchDatasets } from "./datasets";
import { fetchEvents } from "./events";
import { fetchAreaScenes, fetchEveryScene, fetchImagery } from "./imageryFetch";
import { fetchInsights } from "./insights";
import { fetchLosses } from "./losses";
import { fetchOpenWarnings } from "./networkWarnings";
import { fetchProfiles } from "./profiles";
import { fetchRecentReceptions } from "./receptions";
import { fetchReceiveChains } from "./receiveChain";
import { fetchWeekly } from "./reports";
import { fetchNetworkReliability, fetchStationCapture } from "./reliability";
import { fetchResults } from "./results";
import { fetchLatestHeartbeat, fetchNetworkPasses, fetchUpcomingAssignments } from "./schedule";
import { fetchLatestRun } from "./scheduleRun";
import { fetchSatelliteNames } from "./satelliteNames";
import { fetchStationSchedule } from "./stationSchedule";
import { fetchAllStations } from "./stations";
import { fetchTracks } from "./tracks";
import { fetchUptime } from "./uptime";

// What the warmer substitutes; a station id as the platform mints them.
const STATION = "{station}";
const STATION_ID = "st_0123456789ab";
// What the warmer substitutes for each area /api/v1/areas publishes.
const AREA = "{area}";
const AREA_ID = 3;

function routes(): string[] {
  return routesFile
    .split("\n")
    .map((line) => (line.split("#", 1)[0] ?? "").trim())
    .filter((line) => line !== "");
}

async function requests(): Promise<string[]> {
  const urls: string[] = [];
  const fetcher: Fetcher = (url) => {
    urls.push(url);
    return Promise.resolve(new Response(JSON.stringify({ items: [], next_cursor: null })));
  };
  const signal = new AbortController().signal;
  // Each is asked for its URL only; a body it cannot decode is not this test's.
  const calls: Promise<unknown>[] = [
    fetchAllStations(fetcher, signal),
    fetchStationCapture(fetcher, STATION_ID, signal),
    fetchLatestHeartbeat(fetcher, STATION_ID, signal),
    fetchUpcomingAssignments(fetcher, STATION_ID, signal),
    fetchProfiles(fetcher, STATION_ID, signal),
    fetchUptime(fetcher, STATION_ID, signal),
    fetchRecentReceptions(fetcher, STATION_ID, signal),
    fetchReceiveChains(fetcher, STATION_ID, signal),
    fetchNetworkReliability(fetcher, signal),
    fetchOpenWarnings(fetcher, signal),
    fetchLosses(fetcher, null, signal),
    fetchStationSchedule(fetcher, STATION_ID, signal),
    fetchLatestRun(fetcher, signal),
    fetchConditions(fetcher, signal),
    fetchInsights(fetcher, signal),
    fetchTracks(fetcher, signal),
    fetchSatelliteNames(fetcher, signal),
    fetchNetworkPasses(fetcher, signal),
    fetchAggregates(fetcher, signal),
    fetchEvents(fetcher, signal),
    fetchResults(fetcher, null, signal),
    fetchAreas(fetcher, signal),
    // A scene's detail is warmed from this listing, as a package's files are
    // from the datasets', so fetchScene is not one of these (D-376).
    fetchImagery(fetcher, signal),
    fetchEveryScene(fetcher, signal),
    fetchAreaScenes(fetcher, AREA_ID, signal),
    fetchWeekly(fetcher, signal),
    fetchCriteria(fetcher, signal),
    fetchDatasets(fetcher, signal),
    fetchApiReference(fetcher, signal),
  ];
  await Promise.allSettled(calls);
  return urls;
}

describe("the routes the front is warmed with", () => {
  it("are exactly the requests the dashboard makes", async () => {
    const warmed = routes().map((route) => route.replace(STATION, STATION_ID).replace(AREA, String(AREA_ID)));
    expect(new Set(await requests())).toEqual(new Set(warmed));
  });

  it("are listed once each", () => {
    expect(new Set(routes()).size).toBe(routes().length);
  });
});
