// A picture Meridian's own station received (D-406): listed apart from the
// archive's, warned about as prominently as it is shown when its placement is
// unverified, and opened with its reception beside it, where missing evidence
// is said as missing and never as zero.

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import {
  HASH,
  imageryBody,
  RECEIVED_HASH,
  reception,
  receivedBody,
  receivedItem,
  sceneBody,
  sceneItem,
} from "./fixtures-imagery.test-data";
import { AreaScenes, Gallery } from "./Imagery";
import { decodeImagery, decodeSceneDetail, type SceneDetail } from "./imagery";
import { fetchImagery } from "./imageryFetch";
import { SceneBody, SceneFacts } from "./SceneViewer";

vi.mock("./SceneMap", () => ({ SceneMap: () => null }));

const now = new Date("2026-11-20T06:00:00Z");
const WARNING = 'class="placement-warning"';

function listing(...items: Record<string, unknown>[]) {
  return decodeImagery({ ...imageryBody, items });
}

function scene(body: Record<string, unknown>): SceneDetail {
  const read = decodeSceneDetail(body);
  if (!("scene" in read)) throw new Error("expected a scene");
  return read.scene;
}

describe("a received scene in the gallery", () => {
  it("is listed under Received by Meridian, never among the archive's", () => {
    const markup = renderToStaticMarkup(<Gallery read={listing(sceneItem(), receivedItem())} now={now} />);
    const received = markup.indexOf("Received by Meridian");
    const archive = markup.indexOf("Public archive imagery, credited");
    const between = markup.slice(received, archive);
    expect(between).toContain("Meteor-M N2-4 MSU-MR, received by Meridian");
    expect(between).toContain("consistent with the coastline map");
    expect(between).not.toContain("is published yet");
    expect(markup.slice(archive)).not.toContain("MSU-MR");
  });

  it("warns on its card when its placement is unverified, and only then", () => {
    const consistent = renderToStaticMarkup(<Gallery read={listing(receivedItem())} now={now} />);
    const unverified = renderToStaticMarkup(
      <Gallery read={listing(receivedItem({ placement: "unverified" }))} now={now} />,
    );
    expect(consistent).not.toContain(WARNING);
    expect(unverified).toContain(WARNING);
    expect(unverified.indexOf(WARNING)).toBeLessThan(unverified.indexOf("<h4>"));
  });

  it("is shown apart on its area's page too", () => {
    const markup = renderToStaticMarkup(<AreaScenes read={listing(receivedItem(), sceneItem())} now={now} />);
    expect(markup.indexOf("Received by Meridian")).toBeLessThan(markup.indexOf("Public archive imagery"));
  });
});

describe("a received scene opened", () => {
  it("says who received it and how well it is placed, beside the picture's facts", () => {
    const markup = renderToStaticMarkup(<SceneFacts scene={scene(receivedBody())} tiles="loaded" />);
    expect(markup).toContain('href="#/stations/station-001"');
    expect(markup).toContain("ob_17e3898144b9, revision 2 of assignment as_5f0e2c9a1b7d");
    expect(markup).toContain("91% chance usable, from its full model (verdict-1)");
    expect(markup).toContain("median 0.6 km, 95% within 1.4 km");
    expect(markup).toContain("not compared, as none was exported");
    expect(markup).toContain("the swath&#x27;s own spacing on the ground");
    expect(markup).not.toContain(WARNING);
  });

  it("says its doubt before its caption when the placement is unverified", () => {
    const doubtful = reception({
      verdict: "unverified",
      reason: "no coastline crossing could be matched in this image",
      matched: 0,
      median_km: null,
      p95_km: null,
      strips_covered: 0,
    });
    const markup = renderToStaticMarkup(<SceneFacts scene={scene(receivedBody(doubtful))} tiles="loaded" />);
    expect(markup.indexOf(WARNING)).toBeGreaterThan(-1);
    expect(markup.indexOf(WARNING)).toBeLessThan(markup.indexOf("Image of Bengaluru urban received"));
    expect(markup).toContain("median not measured, 95% within not measured");
    expect(markup).not.toContain("0.0 km");
  });

  it("says when no reception verdict exists rather than inventing one", () => {
    const markup = renderToStaticMarkup(
      <SceneFacts scene={scene(receivedBody(reception({}, null)))} tiles="loaded" />,
    );
    expect(markup).toContain("not computed yet");
  });
});

describe("decoding a reception", () => {
  it("refuses an archive scene that claims one, and a received scene without one", () => {
    const archive = sceneBody();
    const claiming = { ...archive, manifest: { ...(archive.manifest as object), reception: reception() } };
    expect(() => decodeSceneDetail(claiming)).toThrow("reception");
    const received = receivedBody();
    const bare = { ...received, manifest: { ...(received.manifest as object), reception: undefined } };
    expect(() => decodeSceneDetail(bare)).toThrow("reception");
  });

  it("refuses line times that were not the decoder's", () => {
    expect(() => decodeSceneDetail(receivedBody(reception({ line_times: "pass_window" })))).toThrow("line_times");
  });
});

describe("a received scene's kind, wherever it is said", () => {
  const body = (detail: SceneDetail) =>
    renderToStaticMarkup(
      <SceneBody scene={detail} selected={null} onSelect={() => undefined} tiles="loaded" onTiles={() => undefined} />,
    );

  it("is labelled as received in the viewer, never as archive imagery", () => {
    const markup = body(scene(receivedBody()));
    expect(markup).toContain("Pictures Meridian&#x27;s own stations received");
    expect(markup).not.toContain("Public archive imagery, credited.");
  });

  it("says its files open where an unverified placement puts them, not where they are", () => {
    const doubtful = reception({ verdict: "unverified", reason: "too few crossings", matched: 2 });
    expect(body(scene(receivedBody(doubtful)))).toContain("where its unverified placement puts them");
    expect(body(scene(receivedBody()))).toContain("in the right place");
  });
});

describe("a received scene's schema and listing", () => {
  it("refuses the archive schema for a received scene, and the received one for an archive's", () => {
    const received = receivedBody();
    const v1 = { ...received, manifest: { ...(received.manifest as object), schema: "imagery-manifest-1" } };
    expect(() => decodeSceneDetail(v1)).toThrow("schema");
    const archive = sceneBody();
    const v2 = { ...archive, manifest: { ...(archive.manifest as object), schema: "imagery-manifest-2" } };
    expect(() => decodeSceneDetail(v2)).toThrow("schema");
  });

  it("refuses a received card without its placement, rather than showing cloud", () => {
    expect(() => listing(receivedItem({ placement: null }))).toThrow("placement");
    expect(() => listing(sceneItem({ placement: "consistent" }))).toThrow("placement");
  });

  it("reads the received class on its own, so one past the mixed first page is still shown", async () => {
    const asked: string[] = [];
    const read = await fetchImagery((url: string) => {
      asked.push(url);
      const items = url.includes("received") ? [receivedItem()] : [sceneItem()];
      return Promise.resolve(new Response(JSON.stringify({ ...imageryBody, items })));
    }, new AbortController().signal);
    expect(asked).toEqual(["/api/v1/imagery", "/api/v1/imagery?source_class=received"]);
    expect("scenes" in read && read.scenes.map((one) => one.sourceClass)).toEqual(["high_resolution", "received"]);
  });

  it("takes received scenes from their own page alone, so a replaced one never shows beside its replacement", async () => {
    const obsolete = receivedItem({ hash: "aaaaaaaaaaaa" });
    const read = await fetchImagery((url: string) => {
      const items = url.includes("received") ? [receivedItem()] : [sceneItem(), obsolete];
      return Promise.resolve(new Response(JSON.stringify({ ...imageryBody, items })));
    }, new AbortController().signal);
    expect("scenes" in read && read.scenes.map((one) => one.hash)).toEqual([HASH, RECEIVED_HASH]);
  });
});
