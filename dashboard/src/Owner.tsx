import { useCallback, useEffect, useState, type SyntheticEvent } from "react";

import { formatDay, formatFrequency, formatUtcClock } from "./format";
import {
  decodeAssignments,
  decodeSession,
  decodeStation,
  decodeWindows,
  isSignedOut,
  ownerRequest,
  type OwnerAssignment,
  type OwnerFetch,
  type OwnerSession,
  type OwnerStation,
  type OwnerWindow,
} from "./owner";
import { OwnerRecords } from "./OwnerRecords";
import { SimBadge } from "./SimBadge";
import { TableScroll } from "./TableScroll";
import { SatelliteName } from "./SatelliteName";

// A station owner's page (D-381–D-385). It is not in the kiosk, and nothing on
// it is published: the platform answers it only for the station the session's
// key is bound to, and no cache keeps a copy.

const browserFetch: OwnerFetch = (url, init) => fetch(url, init);

/** "06:10:33 UTC, 14 Sep": an owner's windows are to the second, not the minute. */
export function formatSecond(iso: string): string {
  return `${formatUtcClock(new Date(iso))}, ${formatDay(iso)}`;
}

function SignIn({ fetcher, onSignedIn }: { fetcher: OwnerFetch; onSignedIn: (session: OwnerSession) => void }) {
  const [problem, setProblem] = useState<string | null>(null);
  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.namedItem("owner-key");
    const key = input instanceof HTMLInputElement ? input.value.trim() : "";
    form.reset();
    ownerRequest(fetcher, "/session", { method: "POST", body: { key } })
      .then((body) => {
        onSignedIn(decodeSession(body));
      })
      .catch((error: unknown) => {
        setProblem(error instanceof Error ? error.message : String(error));
      });
  };
  return (
    <>
      <form className="plan-form" method="post" onSubmit={submit}>
        <label>
          Owner key
          <input name="owner-key" type="password" autoComplete="off" spellCheck={false} required />
        </label>
        <button type="submit">Sign in</button>
      </form>
      <p className="dim">
        The key is the one your network's operator gave you for your station, beginning <code>mok_</code>. It is sent
        once and kept nowhere on this page. You stay signed in for twelve hours at most.
      </p>
      {problem !== null && <p role="alert">{problem}</p>}
    </>
  );
}

function StationFacts({ station }: { station: OwnerStation }) {
  const beat = station.latestHeartbeat;
  return (
    <dl className="figures">
      <div className="figure">
        <dt>Station</dt>
        <dd>
          {station.name} <span className="dim">{station.stationId}</span>{" "}
          {station.simulated && <SimBadge title="A virtual station run by the simulator" />}
        </dd>
      </div>
      <div className="figure">
        <dt>Position, as registered</dt>
        <dd>
          {station.latDeg}°, {station.lonDeg}°, {station.altM} m{" "}
          <span className="dim">published to {station.locationPrecisionDecimals} decimal places</span>
        </dd>
      </div>
      <div className="figure">
        <dt>Last heartbeat</dt>
        <dd>
          {beat === null ? (
            <span className="dim">none yet</span>
          ) : (
            <>
              {formatSecond(beat.receivedAt)}, {beat.state}
              {beat.listeningSatelliteId !== null && ` to ${beat.listeningSatelliteId}`}
              {beat.listeningFreqHz !== null && ` on ${formatFrequency(beat.listeningFreqHz)}`}
              {beat.clockOffsetS !== null && (
                <span className="dim"> clock {beat.clockOffsetS.toFixed(3)} s off</span>
              )}
            </>
          )}
        </dd>
      </div>
    </dl>
  );
}

function Assignments({ assignments }: { assignments: OwnerAssignment[] }) {
  if (assignments.length === 0) {
    return <p className="dim">Nothing is scheduled for this station yet.</p>;
  }
  return (
    <TableScroll label="This station's coming windows">
      <table>
        <thead>
          <tr>
            <th scope="col">Window</th>
            <th scope="col">Satellite</th>
            <th scope="col">Frequency</th>
            <th scope="col">Decision</th>
          </tr>
        </thead>
        <tbody>
          {assignments.map((one) => (
            <tr key={one.assignmentId}>
              <td>
                {formatSecond(one.startAt)} to {formatUtcClock(new Date(one.endAt))}
              </td>
              <td><SatelliteName id={one.satelliteId} /></td>
              <td>{formatFrequency(one.centreFreqHz)}</td>
              <td>
                {one.decision}
                {one.state === "revoked" ? ", taken back" : ""} <span className="dim">{one.reason}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}

function windowBody(form: HTMLFormElement): { starts_at: string; ends_at: string } | null {
  const read = (name: string) => {
    const input = form.elements.namedItem(name);
    const value = input instanceof HTMLInputElement ? input.value : "";
    const instant = new Date(value);
    return value === "" || Number.isNaN(instant.getTime()) ? null : instant.toISOString();
  };
  const startsAt = read("starts-at");
  const endsAt = read("ends-at");
  return startsAt === null || endsAt === null ? null : { starts_at: startsAt, ends_at: endsAt };
}

function WindowList({ windows, withdraw }: { windows: OwnerWindow[]; withdraw: (id: number) => void }) {
  if (windows.length === 0) {
    return <p className="dim">No maintenance is declared.</p>;
  }
  return (
    <ul>
      {windows.map((one) => (
        <li key={one.id}>
          {formatSecond(one.startsAt)} to {formatSecond(one.endsAt)}{" "}
          <button
            type="button"
            onClick={() => {
              withdraw(one.id);
            }}
          >
            Withdraw
          </button>
        </li>
      ))}
    </ul>
  );
}

function Maintenance({
  fetcher,
  windows,
  changed,
}: {
  fetcher: OwnerFetch;
  windows: OwnerWindow[];
  changed: () => void;
}) {
  const [problem, setProblem] = useState<string | null>(null);
  const fail = (error: unknown) => {
    setProblem(error instanceof Error ? error.message : String(error));
  };
  const declare = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = windowBody(event.currentTarget);
    if (body === null) {
      setProblem("Give both a start and an end.");
      return;
    }
    setProblem(null);
    ownerRequest(fetcher, "/station/maintenance", { method: "POST", body }).then(changed).catch(fail);
  };
  const withdraw = (id: number) => {
    ownerRequest(fetcher, `/station/maintenance/${String(id)}`, { method: "DELETE" }).then(changed).catch(fail);
  };
  return (
    <>
      <WindowList windows={windows} withdraw={withdraw} />
      <form className="plan-form" onSubmit={declare}>
        <label>
          Away from, your local time
          <input name="starts-at" type="datetime-local" required />
        </label>
        <label>
          Back by
          <input name="ends-at" type="datetime-local" required />
        </label>
        <button type="submit">Declare maintenance</button>
      </form>
      <p className="dim">
        Passes in the window are not scheduled, and work already given for it is taken back. None of it counts against
        the station. Fourteen days at most, starting within ninety.
      </p>
      {problem !== null && <p role="alert">{problem}</p>}
    </>
  );
}

interface Loaded {
  station: OwnerStation;
  assignments: OwnerAssignment[];
  windows: OwnerWindow[];
}

function useOwnerData(fetcher: OwnerFetch, onSignedOut: () => void): [Loaded | null, string | null, () => void] {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const reload = useCallback(() => {
    Promise.all([
      ownerRequest(fetcher, "/station").then(decodeStation),
      ownerRequest(fetcher, "/station/assignments").then(decodeAssignments),
      ownerRequest(fetcher, "/station/maintenance").then(decodeWindows),
    ])
      .then(([station, assignments, windows]) => {
        setLoaded({ station, assignments, windows });
        setProblem(null);
      })
      .catch((error: unknown) => {
        if (isSignedOut(error)) {
          onSignedOut();
        } else {
          setProblem(error instanceof Error ? error.message : String(error));
        }
      });
  }, [fetcher, onSignedOut]);
  useEffect(reload, [reload]);
  return [loaded, problem, reload];
}

function OwnerPanel({ fetcher, onSignedOut }: { fetcher: OwnerFetch; onSignedOut: () => void }) {
  const [loaded, problem, reload] = useOwnerData(fetcher, onSignedOut);
  const signOut = () => {
    void ownerRequest(fetcher, "/session", { method: "DELETE" }).catch(() => null).finally(onSignedOut);
  };
  return (
    <>
      <p>
        <button type="button" onClick={signOut}>
          Sign out
        </button>
      </p>
      {problem !== null && <p role="alert">The page could not be read: {problem}</p>}
      {loaded === null ? (
        <p className="dim">Reading your station…</p>
      ) : (
        <>
          <StationFacts station={loaded.station} />
          <h3>Coming windows</h3>
          <Assignments assignments={loaded.assignments} />
          <h3>Maintenance</h3>
          <Maintenance fetcher={fetcher} windows={loaded.windows} changed={reload} />
          <OwnerRecords fetcher={fetcher} />
        </>
      )}
    </>
  );
}

type State = { kind: "checking" } | { kind: "signedOut" } | { kind: "signedIn"; session: OwnerSession };

export function OwnerView({ fetcher = browserFetch }: { fetcher?: OwnerFetch }) {
  const [state, setState] = useState<State>({ kind: "checking" });
  const signedOut = useCallback(() => {
    setState({ kind: "signedOut" });
  }, []);
  useEffect(() => {
    ownerRequest(fetcher, "/session")
      .then((body) => {
        setState({ kind: "signedIn", session: decodeSession(body) });
      })
      .catch(signedOut);
  }, [fetcher, signedOut]);
  return (
    <section aria-labelledby="owner-heading">
      <h2 id="owner-heading">Your station</h2>
      {state.kind === "checking" && <p className="dim">Checking whether you are signed in…</p>}
      {state.kind === "signedOut" && (
        <SignIn
          fetcher={fetcher}
          onSignedIn={(session) => {
            setState({ kind: "signedIn", session });
          }}
        />
      )}
      {state.kind === "signedIn" && <OwnerPanel fetcher={fetcher} onSignedOut={signedOut} />}
    </section>
  );
}
