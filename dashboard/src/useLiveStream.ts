// The page's one live stream, for React.

import { useSyncExternalStore } from "react";

import { LiveStream, STREAM_URL, type LiveKind, type LiveState } from "./liveStream";

const page = new LiveStream(() => new EventSource(STREAM_URL));

if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    page.setVisible(document.visibilityState === "visible");
  });
}

const idle = () => () => undefined;

/**
 * Whether the stream is open, and how many times any of ``kinds`` has changed.
 * With no kinds it neither opens the stream nor hears from it.
 */
export function useLiveStream(kinds: readonly LiveKind[]): { isOpen: boolean; changes: number } {
  const isListening = kinds.length > 0;
  const state: LiveState = useSyncExternalStore(isListening ? page.subscribe : idle, page.current, page.current);
  return {
    isOpen: isListening && state.isOpen,
    changes: kinds.reduce((sum, kind) => sum + state.changes[kind], 0),
  };
}
