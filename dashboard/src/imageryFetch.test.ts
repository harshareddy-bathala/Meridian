import { describe, expect, it } from "vitest";

import { HASH, imageryBody, sceneBody, sceneItem } from "./fixtures-imagery.test-data";
import { fetchAreaScenes, fetchEveryScene, fetchImagery, fetchScene, MOST_PAGES } from "./imageryFetch";

describe("the first page and one scene", () => {
  it("asks the platform's own origin, at the address the front keeps", async () => {
    const asked: string[] = [];
    const fetcher = (url: string) => {
      asked.push(url);
      return Promise.resolve(new Response(JSON.stringify(imageryBody)));
    };
    await fetchImagery(fetcher, new AbortController().signal);
    await fetchScene(
      (url) => {
        asked.push(url);
        return Promise.resolve(new Response(JSON.stringify(sceneBody())));
      },
      HASH,
      new AbortController().signal,
    );
    expect(asked).toEqual(["/api/v1/imagery", "/api/v1/imagery?source_class=received", `/api/v1/imagery/${HASH}`]);
  });
});

describe("every page, for the changes page", () => {
  it("follows the cursor, so an old acquisition published today is seen", async () => {
    const asked: string[] = [];
    const older = sceneItem({ hash: "0123456789ab", acquired_at: "2026-10-01T05:00:00Z" });
    const pages: Record<string, unknown> = {
      "/api/v1/imagery?limit=200": { status: "computed", items: [sceneItem()], next_cursor: "c2" },
      "/api/v1/imagery?limit=200&cursor=c2": { status: "computed", items: [older], next_cursor: null },
    };
    const fetcher = (url: string) => {
      asked.push(url);
      return Promise.resolve(new Response(JSON.stringify(pages[url])));
    };
    const read = await fetchEveryScene(fetcher, new AbortController().signal);
    if (!("scenes" in read)) throw new Error("expected scenes");
    expect(asked).toEqual(Object.keys(pages));
    expect(read.scenes.map((one) => one.hash)).toEqual([HASH, "0123456789ab"]);
  });

  it("refuses a listing that never ends rather than cutting it short", async () => {
    let asked = 0;
    const fetcher = () => {
      asked += 1;
      const body = { status: "computed", items: [], next_cursor: `c${String(asked)}` };
      return Promise.resolve(new Response(JSON.stringify(body)));
    };
    await expect(fetchEveryScene(fetcher, new AbortController().signal)).rejects.toThrow("pages");
    expect(asked).toBe(MOST_PAGES);
  });
});

describe("an area's imagery", () => {
  it("asks for the latest scene of each class, and keeps the ones there are", async () => {
    const asked: string[] = [];
    const fetcher = (url: string) => {
      asked.push(url);
      const items = url.includes("daily_wide") || url.includes("received") ? [] : [sceneItem({ hash: url.includes("older") ? "b".repeat(12) : HASH })];
      return Promise.resolve(new Response(JSON.stringify({ status: "computed", items, next_cursor: null })));
    };
    const read = await fetchAreaScenes(fetcher, 3, new AbortController().signal);
    expect(asked).toEqual([
      "/api/v1/imagery?area=3&source_class=high_resolution&limit=1",
      "/api/v1/imagery?area=3&source_class=older_record&limit=1",
      "/api/v1/imagery?area=3&source_class=daily_wide&limit=1",
      "/api/v1/imagery?area=3&source_class=received&limit=1",
    ]);
    expect("scenes" in read && read.scenes.map((one) => one.hash)).toEqual([HASH, "b".repeat(12)]);
  });

  it("says nothing is published when the platform says so", async () => {
    const closed = { status: "not_yet_computed", reason: "No open imagery is published yet." };
    const read = await fetchAreaScenes(
      () => Promise.resolve(new Response(JSON.stringify(closed))),
      3,
      new AbortController().signal,
    );
    expect(read).toEqual({ notYetComputed: "No open imagery is published yet." });
  });
});
