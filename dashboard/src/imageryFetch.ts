/**
 * Reading the published imagery from the platform: the gallery's first page,
 * every page for the changes page, an area's latest scene of each class, and
 * one scene. The decoders, and the rules a scene is held to, are in imagery.ts.
 */
import { getJson, type Fetcher } from "./api";
import {
  decodeImagery,
  decodeImageryPage,
  decodeSceneDetail,
  type ImageryRead,
  type ImageryScene,
  type SceneRead,
  SOURCE_CLASSES,
} from "./imagery";

/** The gallery: the first page, newest acquisition first, and the first page received. */
export async function fetchImagery(fetcher: Fetcher, signal: AbortSignal): Promise<ImageryRead> {
  const [all, received] = await Promise.all([
    getJson(fetcher, "/api/v1/imagery", "the published imagery", signal),
    getJson(fetcher, "/api/v1/imagery?source_class=received", "the imagery Meridian received", signal),
  ]);
  const read = decodeImagery(all);
  const ours = decodeImagery(received);
  if (!("scenes" in read) || !("scenes" in ours)) return read;
  // The first page is mixed and newest first, so a received scene can sit past
  // it: the received section reads its own class, never infers none from this.
  // Its scenes come from that page alone, so two reads taken either side of a
  // replacement never show a picture beside the one that replaced it.
  return { scenes: [...read.scenes.filter((one) => one.sourceClass !== "received"), ...ours.scenes] };
}

/** The most pages the changes page follows before it says the list is too long. */
export const MOST_PAGES = 25;

/**
 * Every published scene, page after page. The listing is ordered by
 * acquisition, so a scene published today of an older acquisition can sit on
 * any page; the changes page, which asks what was published, must read them
 * all. The size cap keeps the list short, and a list longer than
 * ``MOST_PAGES`` pages is refused aloud rather than cut short in silence.
 */
export async function fetchEveryScene(fetcher: Fetcher, signal: AbortSignal): Promise<ImageryRead> {
  const scenes: ImageryScene[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < MOST_PAGES; page += 1) {
    const query = new URLSearchParams({ limit: "200" });
    if (cursor !== null) query.set("cursor", cursor);
    const url = `/api/v1/imagery?${query.toString()}`;
    const read = decodeImageryPage(await getJson(fetcher, url, "the published imagery", signal));
    if ("notYetComputed" in read) return read;
    scenes.push(...read.scenes);
    if (read.nextCursor === null) return { scenes };
    cursor = read.nextCursor;
  }
  throw new Error(`the published imagery runs past ${String(MOST_PAGES)} pages`);
}

/**
 * An area's latest scene of each class, one request a class, so a daily view
 * published every day never crowds the sharper ones out. A class with no scene
 * yet is left out; a deployment that publishes no imagery says so.
 */
export async function fetchAreaScenes(fetcher: Fetcher, areaId: number, signal: AbortSignal): Promise<ImageryRead> {
  const reads = await Promise.all(
    SOURCE_CLASSES.map(async (one) => {
      const url = `/api/v1/imagery?area=${String(areaId)}&source_class=${one}&limit=1`;
      return decodeImagery(await getJson(fetcher, url, "the area's imagery", signal));
    }),
  );
  const closed = reads.find((one) => "notYetComputed" in one);
  if (closed !== undefined) return closed;
  return { scenes: reads.flatMap((one) => ("scenes" in one ? one.scenes : [])) };
}

/** One scene. Not in the routes file: the warmer reads each from the listing. */
export async function fetchScene(fetcher: Fetcher, hash: string, signal: AbortSignal): Promise<SceneRead> {
  const url = `/api/v1/imagery/${encodeURIComponent(hash)}`;
  return decodeSceneDetail(await getJson(fetcher, url, "the scene", signal));
}
