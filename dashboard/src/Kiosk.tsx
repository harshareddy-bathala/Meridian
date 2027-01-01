import { useEffect, useState } from "react";

import { ReportsView } from "./Reports";
import { ResultsView } from "./Results";
import { Live } from "./Live";
import type { Route } from "./route";
import { ScheduleView } from "./ScheduleTimeline";
import { useStations } from "./useStations";

// Every view in turn, for a screen nobody touches. Each is the view itself,
// with its own snapshot note and its own simulated badges, so nothing on the
// screen says more than the view would on a desk. The globe turns slowly while
// nobody touches the screen, and stops with the cycle when somebody does (D-409).

/** How long each view stays up. */
export const KIOSK_STEP_MS = 20_000;

/** How long a touch, a click or a key holds the cycle still. */
export const KIOSK_HOLD_MS = 60_000;

const STEPS = ["live", "schedule", "results", "reports"] as const;

function useCycle(): { step: number; held: boolean; hold: () => void } {
  const [step, setStep] = useState(0);
  /** How many times the screen has been touched; each one starts the hold again. */
  const [touches, setTouches] = useState(0);
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (touches === 0) {
      return;
    }
    const timer = window.setTimeout(() => {
      setHeld(false);
    }, KIOSK_HOLD_MS);
    return () => {
      window.clearTimeout(timer);
    };
  }, [touches]);
  useEffect(() => {
    if (held) {
      return;
    }
    const timer = window.setInterval(() => {
      setStep((previous) => (previous + 1) % STEPS.length);
    }, KIOSK_STEP_MS);
    return () => {
      window.clearInterval(timer);
    };
  }, [held]);
  const hold = () => {
    setHeld(true);
    setTouches((previous) => previous + 1);
  };
  return { step, held, hold };
}

interface StepProps {
  name: (typeof STEPS)[number];
  shown: string | null;
  go: (route: Route) => void;
  held: boolean;
}

function KioskStep({ name, shown, go, held }: StepProps) {
  switch (name) {
    case "live":
      return <Live go={go} turning={!held} />;
    case "schedule":
      return <ScheduleView stationId={shown} go={go} />;
    case "results":
      return <ResultsView go={go} />;
    case "reports":
      return <ReportsView />;
  }
}

export function Kiosk({ go }: { go: (route: Route) => void }) {
  const { step, held, hold } = useCycle();
  const directory = useStations();
  // The schedule shows a station that is being heard, so the screen is not empty.
  const shown = directory.stations?.find((one) => one.liveness === "online")?.stationId ?? null;
  const name = STEPS[step % STEPS.length] ?? "live";
  return (
    <div className="kiosk" onPointerDown={hold} onKeyDown={hold} role="presentation">
      <p className="dim kiosk-step" aria-live="polite">
        {name.charAt(0).toUpperCase() + name.slice(1)}, view {step + 1} of {STEPS.length}. Touch to hold it here.
      </p>
      <KioskStep name={name} shown={shown} go={go} held={held} />
    </div>
  );
}
