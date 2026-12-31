import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  LINGER_MS,
  LIVE_KINDS,
  LiveStream,
  RETRY_MS,
  SILENCE_MS,
  SPREAD_MS,
  type LiveKind,
  type Source,
} from "./liveStream";

// What a view may conclude from the stream: open means it would be told of a
// change, and every gap ends with everything read again (D-410).

type Listener = (event: MessageEvent<string>) => void;

class FakeSource implements Source {
  readyState = 0;
  private readonly listeners = new Map<string, Listener>();

  addEventListener(type: string, listener: Listener): void {
    this.listeners.set(type, listener);
  }

  close(): void {
    this.readyState = 2;
  }

  say(type: string, data = ""): void {
    this.listeners.get(type)?.({ data } as MessageEvent<string>);
  }

  open(): void {
    this.readyState = 1;
    this.say("open");
  }

  change(kinds: string[]): void {
    this.say("change", JSON.stringify({ kinds, at: "2026-12-31T16:21:00Z" }));
  }

  fail(readyState: 0 | 2): void {
    this.readyState = readyState;
    this.say("error");
  }
}

let sources: FakeSource[];
let stream: LiveStream;
let leave: () => void;

function latest(): FakeSource {
  const source = sources.at(-1);
  if (source === undefined) throw new Error("no stream was opened");
  return source;
}

function changed(): LiveKind[] {
  vi.advanceTimersByTime(SPREAD_MS);
  const { changes } = stream.current();
  return LIVE_KINDS.filter((kind) => changes[kind] > 0);
}

beforeEach(() => {
  vi.useFakeTimers();
  sources = [];
  stream = new LiveStream(() => {
    sources.push(new FakeSource());
    return latest();
  });
  leave = stream.subscribe(() => undefined);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("the live stream", () => {
  it("is open only once it has answered, and starts with nothing changed", () => {
    expect(stream.current().isOpen).toBe(false);
    latest().open();
    latest().change([]);
    expect(stream.current().isOpen).toBe(true);
    expect(changed()).toEqual([]);
  });

  it("counts up the kinds named, and leaves out one it does not know", () => {
    latest().open();
    latest().change(["warnings", "something-newer"]);
    expect(changed()).toEqual(["warnings"]);
  });

  it("waits a moment before telling, so that readers do not all ask at once", () => {
    stream = new LiveStream(() => {
      sources.push(new FakeSource());
      return latest();
    }, () => 0.5);
    stream.subscribe(() => undefined);
    latest().open();
    latest().change(["events"]);
    vi.advanceTimersByTime(SPREAD_MS / 2 - 1);
    expect(stream.current().changes.events).toBe(0);
    vi.advanceTimersByTime(1);
    expect(stream.current().changes.events).toBe(1);
  });

  it("reads everything again when the platform goes, and tries again later", () => {
    latest().open();
    latest().fail(2);
    expect(stream.current().isOpen).toBe(false);
    expect(changed()).toEqual([...LIVE_KINDS]);

    expect(sources).toHaveLength(1);
    vi.advanceTimersByTime(RETRY_MS);
    expect(sources).toHaveLength(2);
  });

  it("leaves a broken connection to the browser, which reconnects by itself", () => {
    latest().open();
    latest().fail(0);
    expect(stream.current().isOpen).toBe(false);
    latest().open();
    expect(stream.current().isOpen).toBe(true);
    expect(sources).toHaveLength(1);
  });
});

describe("the live stream, over a page's life", () => {
  it("does not believe a stream that has gone quiet", () => {
    latest().open();
    vi.advanceTimersByTime(SILENCE_MS - 1);
    latest().say("alive", "{}");
    vi.advanceTimersByTime(SILENCE_MS - 1);
    expect(stream.current().isOpen).toBe(true);
    vi.advanceTimersByTime(1);
    expect(stream.current().isOpen).toBe(false);
    expect(latest().readyState).toBe(2);
  });

  it("closes while the page is hidden, and catches up when it is looked at", () => {
    latest().open();
    stream.setVisible(false);
    expect(latest().readyState).toBe(2);
    expect(changed()).toEqual([]);

    stream.setVisible(true);
    latest().open();
    expect(changed()).toEqual([...LIVE_KINDS]);
  });

  it("stays open from one view to the next, and closes after the last", () => {
    latest().open();
    leave();
    vi.advanceTimersByTime(LINGER_MS - 1);
    leave = stream.subscribe(() => undefined);
    vi.advanceTimersByTime(LINGER_MS);
    expect(sources).toHaveLength(1);
    expect(stream.current().isOpen).toBe(true);

    leave();
    vi.advanceTimersByTime(LINGER_MS);
    expect(latest().readyState).toBe(2);

    stream.subscribe(() => undefined);
    latest().open();
    expect(changed()).toEqual([]);
  });
});
