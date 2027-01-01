import { useEffect, useState } from "react";

import { formatMinute } from "./format";
import { ownerRequest, type OwnerFetch } from "./owner";
import { decodeLosses, decodeReports, RECEPTIONS_CSV, type OwnerLoss, type OwnerReport } from "./ownerRecords";
import { SatelliteName } from "./SatelliteName";

// The owner's records: the reports written for the station, its losses with
// every cause tested, and a download of every reception. Read once when the
// panel opens; the page is not live.

interface Records {
  reports: OwnerReport[];
  losses: OwnerLoss[];
}

function Reports({ reports }: { reports: OwnerReport[] }) {
  if (reports.length === 0) {
    return (
      <p className="dim">
        No reports have been written for this station. They go to stations the network&apos;s team operates.
      </p>
    );
  }
  return (
    <>
      {reports.map((one) => (
        <details key={one.id}>
          <summary>
            {one.subject ?? `A ${one.kind} report`} <span className="dim">{formatMinute(one.queuedAt)}, {one.state}</span>
          </summary>
          {one.body === null ? (
            <p className="dim">What this report was written from is no longer stored.</p>
          ) : (
            <pre className="report-body">{one.body}</pre>
          )}
        </details>
      ))}
    </>
  );
}

function Losses({ losses }: { losses: OwnerLoss[] }) {
  if (losses.length === 0) {
    return <p className="dim">No lost pass of this station has been diagnosed.</p>;
  }
  return (
    <ul>
      {losses.map((one) => (
        <li key={one.diagnosisId}>
          {formatMinute(one.windowStart)}, <SatelliteName id={one.satelliteId} />: <strong>{one.cause.replaceAll("_", " ")}</strong>{" "}
          <span className="dim">
            {one.classification.replaceAll("_", " ")}; tested{" "}
            {one.tested.map((test) => `${test.cause.replaceAll("_", " ")}${test.fired ? " (fired)" : ""}`).join(", ")}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function OwnerRecords({ fetcher }: { fetcher: OwnerFetch }) {
  const [records, setRecords] = useState<Records | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([
      ownerRequest(fetcher, "/station/reports").then(decodeReports),
      ownerRequest(fetcher, "/station/losses").then(decodeLosses),
    ])
      .then(([reports, losses]) => {
        setRecords({ reports, losses });
      })
      .catch((error: unknown) => {
        setProblem(error instanceof Error ? error.message : String(error));
      });
  }, [fetcher]);
  return (
    <>
      <h3>Reports</h3>
      {records === null ? <p className="dim">Reading…</p> : <Reports reports={records.reports} />}
      <h3>Losses, in full</h3>
      {records === null ? <p className="dim">Reading…</p> : <Losses losses={records.losses} />}
      <h3>Every reception</h3>
      <p>
        <a href={RECEPTIONS_CSV} download>
          Download this station&apos;s receptions as CSV
        </a>{" "}
        <span className="dim">exact times and signal figures, each row marked simulated or not</span>
      </p>
      {problem !== null && <p role="alert">The records could not be read: {problem}</p>}
    </>
  );
}
