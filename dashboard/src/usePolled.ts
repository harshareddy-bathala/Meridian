import { useEffect, useState } from "react";

import type { Fetcher } from "./api";
import type { LiveKind } from "./liveStream";
import { type Snapshot, watchSnapshots } from "./snapshot";
import { REFRESH_MS } from "./refresh";
import { useLiveStream } from "./useLiveStream";

// One read, refreshed on a timer, for a view of its own. Each refresh runs
// through a new snapshot watch, so a view drawn from the front's kept copy says
// so until the first refresh the platform answers (D-284), and a failed refresh
// keeps the last value on screen beside its reason.

export interface Polled<T> {
  /** The last value that loaded; null until one has. */
  value: T | null;
  /** When `value` was made: the copy's own time for a snapshot. */
  fetchedAt: Date | null;
  snapshot: Snapshot | null;
  /** Why the most recent refresh failed, or null if it succeeded. */
  error: string | null;
}

/** How often a view is read again while the stream would say it had changed. */
export const SAFETY_MS = 300_000;

const NOT_STREAMED: readonly LiveKind[] = [];

export type Load<T> = (fetcher: Fetcher, signal: AbortSignal) => Promise<T>;

/**
 * ``load`` every ``intervalMs``, from now. ``key`` names what is loaded: a new
 * key starts again from nothing, so one station's figures are never shown under
 * another's name.
 *
 * ``kinds`` names what the live stream calls this view's changes. While the
 * stream is open the view is read when one of them changes, and only rarely
 * otherwise. While it is not, the view is polled as if there were no stream.
 */
export function usePolled<T>(
  key: string,
  load: Load<T>,
  intervalMs: number = REFRESH_MS,
  kinds: readonly LiveKind[] = NOT_STREAMED,
): Polled<T> {
  const { isOpen, changes } = useLiveStream(kinds);
  const everyMs = isOpen ? Math.max(intervalMs, SAFETY_MS) : intervalMs;
  const empty: Polled<T> = { value: null, fetchedAt: null, snapshot: null, error: null };
  const [state, setState] = useState<{ key: string; polled: Polled<T> }>({ key, polled: empty });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => {
      const watch = watchSnapshots();
      load(watch.fetcher, controller.signal)
        .then((value) => {
          const snapshot = watch.snapshot();
          setState({
            key,
            polled: { value, fetchedAt: snapshot?.takenAt ?? new Date(), snapshot, error: null },
          });
        })
        .catch((error: unknown) => {
          if (!controller.signal.aborted) {
            setState((previous) => ({
              key,
              polled: { ...(previous.key === key ? previous.polled : empty), error: String(error) },
            }));
          }
        });
    };
    refresh();
    return () => {
      controller.abort();
    };
    // `load` is a module function bound to `key`; a new key is a new read, and
    // so is each tick of the timer and each change the stream tells of.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick, changes]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setTick((previous) => previous + 1);
    }, everyMs);
    return () => {
      window.clearInterval(timer);
    };
  }, [key, everyMs]);

  return state.key === key ? state.polled : empty;
}
