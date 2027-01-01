// How many stations there are and how they are, in one line, with the simulated
// ones said to be simulated (rule 5).

import { livenessLabel } from "./format";
import { SimBadge } from "./SimBadge";
import { LIVENESS, type Station } from "./stations";

/** How much of the fleet is simulated, said so it cannot be read as measured. */
export function simulatedShare(simulated: number, total: number): string {
  if (simulated < total) return `${String(simulated)} simulated`;
  return total === 1 ? "simulated" : "all simulated";
}

export function Fleet({ stations }: { stations: Station[] }) {
  const counts = LIVENESS.map((state) => ({
    state,
    n: stations.filter((one) => one.liveness === state).length,
  })).filter((one) => one.n > 0);
  const simulated = stations.filter((one) => one.simulated).length;
  return (
    <p>
      {stations.length} {stations.length === 1 ? "station" : "stations"}:{" "}
      {counts.map((one) => `${String(one.n)} ${livenessLabel(one.state).toLowerCase()}`).join(", ")}
      {simulated > 0 && (
        <>
          , {simulatedShare(simulated, stations.length)}{" "}
          <SimBadge title="Virtual stations run by the simulator" />
        </>
      )}
    </p>
  );
}
