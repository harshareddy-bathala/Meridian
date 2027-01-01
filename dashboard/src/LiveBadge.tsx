// How fresh the page is, in one word: told of changes, asking for them, or
// showing a kept copy (D-284, D-410).

import type { LiveKind } from "./liveStream";
import type { Snapshot } from "./snapshot";
import { useLiveStream } from "./useLiveStream";

const ANY: readonly LiveKind[] = ["passes"];

export function LiveBadge({ snapshot }: { snapshot: Snapshot | null }) {
  const { isOpen } = useLiveStream(ANY);
  if (snapshot !== null) return <span className="badge badge-warning">Snapshot</span>;
  if (isOpen) {
    return (
      <span className="badge badge-live" title="Updates as soon as something changes">
        Live
      </span>
    );
  }
  return (
    <span className="badge" title="Checks for changes every 30 seconds">
      Polling
    </span>
  );
}
