// The platform's live stream, and what a view may conclude from it (D-410).
//
// The stream says which views have changed and never what they say now, so a
// view still reads its own figures. All this holds is whether the stream is
// open, and a count for each kind that goes up when that kind changed.
//
// An open stream means "ask rarely", so everything here errs towards closed. A
// stream that says nothing for three keepalives is dead, whatever the browser
// believes. And whenever a gap may have hidden a change, every kind counts up.

export const STREAM_URL = "/api/v1/live/stream";

export const LIVE_KINDS = ["stations", "passes", "events", "warnings", "conditions", "tracks"] as const;
export type LiveKind = (typeof LIVE_KINDS)[number];

/** Three of the platform's ten-second keepalives. */
export const SILENCE_MS = 30_000;
/** How long before a refused or dead stream is tried again. */
export const RETRY_MS = 60_000;
/** How long the stream outlives its last listener, so that going from one view to
 * the next does not close it and open it again. */
export const LINGER_MS = 5_000;
/** Every reader hears of a change at once; this spreads what they then ask. */
export const SPREAD_MS = 1_500;

export interface LiveState {
  isOpen: boolean;
  /** How many times each kind has changed since the page opened. */
  changes: Record<LiveKind, number>;
}

/** The part of ``EventSource`` used here, so a test can stand in for it. */
export interface Source {
  addEventListener: (type: string, listener: (event: MessageEvent<string>) => void) => void;
  close: () => void;
  readonly readyState: number;
}

const CLOSED = 2;

function kindsOf(data: string): LiveKind[] {
  const body: unknown = JSON.parse(data);
  if (typeof body !== "object" || body === null || !("kinds" in body) || !Array.isArray(body.kinds)) {
    throw new Error("live stream: expected an object with kinds");
  }
  const told: unknown[] = body.kinds;
  // A kind this build does not know is a newer platform's, and not ours to read.
  return LIVE_KINDS.filter((kind) => told.includes(kind));
}

/** One stream for the whole page, open only while a view is listening. */
export class LiveStream {
  private state: LiveState = {
    isOpen: false,
    changes: { stations: 0, passes: 0, events: 0, warnings: 0, conditions: 0, tracks: 0 },
  };
  private readonly listeners = new Set<() => void>();
  private source: Source | null = null;
  private hasOpened = false;
  private silence: ReturnType<typeof setTimeout> | undefined;
  private retry: ReturnType<typeof setTimeout> | undefined;
  private linger: ReturnType<typeof setTimeout> | undefined;
  private spread: ReturnType<typeof setTimeout> | undefined;
  private readonly waiting = new Set<LiveKind>();

  constructor(
    private readonly connect: () => Source,
    private readonly random: () => number = Math.random,
  ) {}

  readonly current = (): LiveState => this.state;

  /** Opens the stream for the first listener and closes it after the last. */
  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    clearTimeout(this.linger);
    if (this.listeners.size === 1 && this.source === null) this.start();
    return () => {
      this.listeners.delete(listener);
      if (this.listeners.size > 0) return;
      this.linger = setTimeout(() => {
        this.stop();
        // Whoever listens next has just read its view, so has missed nothing.
        this.hasOpened = false;
      }, LINGER_MS);
    };
  };

  /** A hidden page gives its place back, and catches up when it is looked at. */
  readonly setVisible = (isVisible: boolean): void => {
    if (!isVisible) this.stop();
    else if (this.listeners.size > 0 && this.source === null) this.start();
  };

  private start(): void {
    clearTimeout(this.retry);
    const source = this.connect();
    this.source = source;
    const heard = (listener?: (data: string) => void) => (event: MessageEvent<string>) => {
      if (this.source !== source) return;
      this.expectMore();
      listener?.(event.data);
    };
    source.addEventListener("open", heard(() => {
      this.opened();
    }));
    source.addEventListener("alive", heard());
    source.addEventListener("change", heard((data) => {
      this.changed(kindsOf(data));
    }));
    source.addEventListener("error", () => {
      if (this.source !== source) return;
      this.closed();
      // The browser reconnects a stream that broke, with the last id it had. One
      // that was refused it gives up on, and that is ours to try again.
      if (source.readyState === CLOSED) this.tryLater();
      else this.expectMore();
    });
    this.expectMore();
  }

  private stop(): void {
    clearTimeout(this.silence);
    clearTimeout(this.retry);
    this.source?.close();
    this.source = null;
    this.set({ isOpen: false });
  }

  private opened(): void {
    // The first time, the views have only just been read. After a gap, a new
    // connection cannot say what it missed, so everything is read again.
    if (this.hasOpened && !this.state.isOpen) this.changed(LIVE_KINDS);
    this.hasOpened = true;
    this.set({ isOpen: true });
  }

  private closed(): void {
    clearTimeout(this.silence);
    if (this.state.isOpen) {
      this.set({ isOpen: false });
      // At once, not at the next poll: if the platform has gone, the reader
      // should see a snapshot marked as one.
      this.changed(LIVE_KINDS);
    }
  }

  private tryLater(): void {
    clearTimeout(this.silence);
    this.source?.close();
    this.source = null;
    clearTimeout(this.retry);
    this.retry = setTimeout(() => {
      this.start();
    }, RETRY_MS);
  }

  private expectMore(): void {
    clearTimeout(this.silence);
    this.silence = setTimeout(() => {
      this.closed();
      this.tryLater();
    }, SILENCE_MS);
  }

  private changed(kinds: readonly LiveKind[]): void {
    for (const kind of kinds) this.waiting.add(kind);
    if (this.waiting.size === 0 || this.spread !== undefined) return;
    this.spread = setTimeout(() => {
      this.spread = undefined;
      const changes = { ...this.state.changes };
      for (const kind of this.waiting) changes[kind] += 1;
      this.waiting.clear();
      this.set({ changes });
    }, this.random() * SPREAD_MS);
  }

  private set(next: Partial<LiveState>): void {
    this.state = { ...this.state, ...next };
    for (const listener of this.listeners) listener();
  }
}
