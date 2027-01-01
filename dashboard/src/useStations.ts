import { useEffect, useState } from "react";

import { REFRESH_MS } from "./refresh";
import { type Snapshot, watchSnapshots } from "./snapshot";
import { fetchAllStations, type Station } from "./stations";
import { useLiveStream } from "./useLiveStream";

const STATIONS = ["stations"] as const;

export interface StationsState {
  /** The last directory that loaded, kept on screen through a failed refresh. */
  stations: Station[] | null;
  /**
   * When `stations` was made: liveness was derived at about this instant. For
   * a snapshot, the instant the platform made it, not the instant it arrived.
   */
  fetchedAt: Date | null;
  /** Set when the list is the front's kept copy rather than the platform's answer. */
  snapshot: Snapshot | null;
  /** Why the most recent refresh failed, or null if it succeeded. */
  error: string | null;
}

/**
 * The directory, read again when the stream says a station joined, left or
 * changed liveness, and every 30 s whether or not it does: it shows how long ago
 * each station was heard, and a heartbeat alone is not a change (D-410).
 */
export function useStations(): StationsState {
  const { changes } = useLiveStream(STATIONS);
  const [state, setState] = useState<StationsState>({
    stations: null,
    fetchedAt: null,
    snapshot: null,
    error: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => {
      const watch = watchSnapshots();
      fetchAllStations(watch.fetcher, controller.signal)
        .then((stations) => {
          const snapshot = watch.snapshot();
          const fetchedAt = snapshot?.takenAt ?? new Date();
          setState({ stations, fetchedAt, snapshot, error: null });
        })
        .catch((error: unknown) => {
          if (!controller.signal.aborted) {
            setState((previous) => ({ ...previous, error: String(error) }));
          }
        });
    };
    refresh();
    const timer = window.setInterval(refresh, REFRESH_MS);
    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, [changes]);

  return state;
}
