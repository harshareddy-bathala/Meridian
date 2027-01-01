import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Fleet, simulatedShare } from "./Fleet";
import { SatelliteName, SatelliteNamesFrom } from "./SatelliteName";
import { fetchSatelliteNames } from "./satelliteNames";

const page = (items: unknown[], next: string | null) =>
  Promise.resolve(new Response(JSON.stringify({ items, next_cursor: next })));

describe("satellite names", () => {
  it("are read across every page of the catalogue", async () => {
    const asked: string[] = [];
    const names = await fetchSatelliteNames((url) => {
      asked.push(url);
      return asked.length === 1
        ? page([{ satellite_id: "norad:57166", name: "Meteor-M2-3" }], "c 1")
        : page([{ satellite_id: "norad:59051", name: "Meteor-M2-4" }], null);
    }, new AbortController().signal);

    expect(asked).toEqual(["/api/v1/satellites?limit=200", "/api/v1/satellites?limit=200&cursor=c+1"]);
    expect(names.get("norad:59051")).toBe("Meteor-M2-4");
  });

  it("stand in for the catalogue number, which stays as the title", () => {
    const html = renderToStaticMarkup(
      <SatelliteNamesFrom names={new Map([["norad:57166", "Meteor-M2-3"]])}>
        <SatelliteName id="norad:57166" />
      </SatelliteNamesFrom>,
    );
    expect(html).toBe('<span title="norad:57166">Meteor-M2-3</span>');
  });

  it("fall back to the catalogue number until they load", () => {
    expect(renderToStaticMarkup(<SatelliteName id="norad:57166" />)).toContain("norad:57166");
  });
});

describe("the fleet line", () => {
  it("says how much of the fleet is simulated", () => {
    expect(simulatedShare(6, 6)).toBe("all simulated");
    expect(simulatedShare(1, 1)).toBe("simulated");
    expect(simulatedShare(5, 6)).toBe("5 simulated");
  });

  it("says nothing of simulation when no station is simulated", () => {
    expect(renderToStaticMarkup(<Fleet stations={[]} />)).not.toContain("simulated");
  });
});
