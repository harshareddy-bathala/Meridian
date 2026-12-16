import { formatMinute } from "./format";
import { offsetLabel, placementLine, type Reception, verdictLabel } from "./imageryReception";

// A received scene's reception, beside its picture (D-406): which station and
// observation it came from, the reception verdict, and how the picture was
// placed, with the evidence for it. Missing evidence is "not measured", never 0.

/** Said before the caption, as prominently as the picture: a doubt about where it is. */
export function PlacementWarning({ reception }: { reception: Reception | null }) {
  if (reception?.placement.verdict !== "unverified") return null;
  return (
    <p className="placement-warning" role="note">
      {placementLine(reception.placement)}
    </p>
  );
}

export function ReceptionFacts({ reception }: { reception: Reception }) {
  const placement = reception.placement;
  return (
    <>
      <h3>How it was received and placed</h3>
      <dl className="figure">
        <dt>Station</dt>
        <dd>
          <a href={`#/stations/${encodeURIComponent(reception.stationId)}`}>{reception.stationId}</a>
        </dd>
        <dt>Observation</dt>
        <dd>
          {reception.observationId}, revision {reception.revision} of assignment {reception.assignmentId}
        </dd>
        <dt>Reception verdict</dt>
        <dd>{verdictLabel(reception.verdict)}</dd>
        <dt>Placement</dt>
        <dd>{placementLine(placement)}</dd>
        <dt>Coast crossings</dt>
        <dd>
          {placement.matched} matched, {placement.unmatched} not matched, across {placement.stripsCovered} of the
          swath&apos;s 5 strips
        </dd>
        <dt>Offsets from the map</dt>
        <dd>
          median {offsetLabel(placement.medianKm)}, 95% within {offsetLabel(placement.p95Km)}
        </dd>
        <dt>Decoder&apos;s own placement</dt>
        <dd>
          {placement.decoderP95Km === null
            ? "not compared, as none was exported"
            : `agrees to within ${offsetLabel(placement.decoderP95Km)} for 95% of points`}
        </dd>
        <dt>Orbit</dt>
        <dd>the element set of {formatMinute(placement.elementSetEpoch)}, with the decoder&apos;s own line times</dd>
      </dl>
    </>
  );
}
