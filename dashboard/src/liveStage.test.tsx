// The words around the globe (D-409): what is tracked, what has run out, when
// each card's data was read, and the same facts as a table.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { assignmentBody, tracksBody } from "./fixtures.test-data";
import { Card } from "./LiveCards";
import { expiredNote, liveLede } from "./LiveStage";
import { EMPTY_SKY } from "./map/skyFeatures";
import { decodeAssignment } from "./schedule";
import { describePlace, SkyTable } from "./SkyTable";
import type { Station } from "./stations";
import { decodeTracks } from "./tracks";

vi.mock("./map/MeridianMap", () => ({ MeridianMap: () => null }));

const T0 = Date.parse("2026-11-07T14:00:00Z");

const station: Station = {
  stationId: "st_1",
  name: "Rooftop",
  operator: "meridian",
  latDeg: 12.97,
  lonDeg: 77.59,
  altM: 920,
  locationPrecisionDecimals: 2,
  simulated: true,
  liveness: "online",
  lastHeartbeatAt: null,
  registeredAt: "2026-11-01T00:00:00Z",
};
const measured = { ...station, stationId: "st_2", name: "Bench", simulated: false };
const pass = decodeAssignment(
  { ...assignmentBody("as_1"), start_at: "2026-11-07T14:00:00Z", end_at: "2026-11-07T14:02:00Z" },
  "as_1",
);
const sky = { ...EMPTY_SKY, tracks: decodeTracks(tracksBody).satellites, passes: [pass] };
const names = new Map([["st_1", "Rooftop"]]);

describe("the sentence at the top", () => {
  it("says how much of the fleet is simulated, and which passes are on", () => {
    expect(liveLede([station, measured], 1, [pass], T0)).toBe(
      "1 satellite tracked over 2 stations, 1 simulated. 1 scheduled pass is under way.",
    );
    expect(liveLede([station], 2, [], T0)).toBe(
      "2 satellites tracked over 1 station, simulated. No scheduled pass is under way.",
    );
  });

  it("claims nothing it has not read", () => {
    expect(liveLede([measured], null, null, T0)).toBe("1 station.");
  });
});

describe("a track that has run out", () => {
  it("is said beside the globe, and only then", () => {
    expect(expiredNote(sky, T0)).toBeUndefined();
    expect(expiredNote(sky, T0 + 600_000)).toContain("Track expired: Meteor-M2-3.");
  });

  it("is said in the table, in place of the passes", () => {
    const late = renderToStaticMarkup(<SkyTable sky={sky} nowMs={T0 + 600_000} stations={[]} names={names} open />);
    expect(late).toContain("Track expired: last predicted for 14:02:00 UTC");
  });
});

describe("the map as a table", () => {
  const table = renderToStaticMarkup(
    <SkyTable sky={sky} nowMs={T0} stations={[station, measured]} names={names} open={false} />,
  );

  it("gives each satellite's place, height and passes, and says which are simulated", () => {
    expect(table).toContain("10° N, 178° E");
    expect(table).toContain("820 km");
    expect(table).toContain("Rooftop (simulated)");
  });

  it("lists every station, and marks the simulated one alone", () => {
    expect(table).toContain('href="#/stations/st_2"');
    expect(table.split("badge-simulated").length - 1).toBe(1);
  });

  it("is closed until asked for, and open where there is no map", () => {
    expect(table).not.toContain("<details open");
    const open = renderToStaticMarkup(<SkyTable sky={sky} nowMs={T0} stations={[]} names={names} open />);
    expect(open).toMatch(/<details[^>]* open/);
  });

  it("writes a place to the degree, with its hemispheres", () => {
    expect(describePlace(-33.6, -70.4)).toBe("34° S, 70° W");
  });
});

describe("a card", () => {
  it("says when its data was read, and nothing before it has been", () => {
    const now = new Date(T0);
    const card = (readAt: Date | null) =>
      renderToStaticMarkup(
        <Card id="c" title="Orbits" readAt={readAt} now={now}>
          words
        </Card>,
      );
    expect(card(new Date(T0 - 42_000))).toContain("Read 42 s ago");
    expect(card(null)).not.toContain("Read");
  });
});
