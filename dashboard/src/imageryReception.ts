// What a received scene says about the reception it came from (D-406).
//
// A scene one of Meridian's own stations received states its station, its
// observation and revision, the reception verdict as stored or null, and how
// its picture was placed: the coastline check's verdict and reason, the
// offsets measured, and the decoder's own offset or null. Missing evidence is
// null, never zero, and the page says "not measured" where it is (D-394).
//
// An `unverified` placement is said as prominently as the picture is shown: a
// reader who trusts the graticule of such a picture is misled by every marker.

import { asNumber, asObject, asOneOf, asString, DecodeError, type Fields } from "./decode";

export const PLACEMENT_VERDICTS = ["consistent", "unverified"] as const;
export type PlacementVerdict = (typeof PLACEMENT_VERDICTS)[number];

export interface Placement {
  verdict: PlacementVerdict;
  reason: string;
  matched: number;
  unmatched: number;
  medianKm: number | null;
  p95Km: number | null;
  stripsCovered: number;
  decoderP95Km: number | null;
  elementSetEpoch: string;
}

export interface ReceptionVerdict {
  probabilityUsable: number;
  route: "full" | "snr" | "outcome";
  method: string;
}

export interface Reception {
  stationId: string;
  /** The pass the station was given: the same for every revision of it. */
  assignmentId: string;
  /** This revision's public id, `ob_` and twelve hex digits (D-027). */
  observationId: string;
  revision: number;
  verdict: ReceptionVerdict | null;
  placement: Placement;
}

/** What the received section is, in a reader's words; also the viewer's label. */
export const RECEIVED_KIND =
  "Pictures Meridian's own stations received, each placed from the orbit it was flown on and checked against a coastline map.";

function nullableNumber(fields: Fields, key: string, path: string): number | null {
  return fields[key] === null ? null : asNumber(fields, key, path);
}

function decodePlacement(value: unknown, path: string): Placement {
  const fields = asObject(value, path);
  if (fields.line_times !== "decoder") {
    throw new DecodeError(`${path}.line_times`, '"decoder"');
  }
  const placement = {
    verdict: asOneOf(fields, "verdict", PLACEMENT_VERDICTS, path),
    reason: asString(fields, "reason", path),
    matched: asNumber(fields, "matched", path),
    unmatched: asNumber(fields, "unmatched", path),
    medianKm: nullableNumber(fields, "median_km", path),
    p95Km: nullableNumber(fields, "p95_km", path),
    stripsCovered: asNumber(fields, "strips_covered", path),
    decoderP95Km: nullableNumber(fields, "decoder_p95_km", path),
    elementSetEpoch: asString(fields, "element_set_epoch", path),
  };
  if (placement.verdict === "consistent" && (placement.p95Km === null || placement.matched < 1)) {
    throw new DecodeError(`${path}.verdict`, "a consistent placement with what it measured");
  }
  return placement;
}

function decodeVerdict(value: unknown, path: string): ReceptionVerdict | null {
  if (value === null) return null;
  const fields = asObject(value, path);
  return {
    probabilityUsable: asNumber(fields, "probability_usable", path),
    route: asOneOf(fields, "route", ["full", "snr", "outcome"] as const, path),
    method: asString(fields, "method", path),
  };
}

const OBSERVATION_ID = /^ob_[0-9a-f]{12}$/;
const SCHEMA = { archive: "imagery-manifest-1", received: "imagery-manifest-2" } as const;

/** A listed scene's placement: stated for a received scene, and only for one. */
export function decodeListedPlacement(fields: Fields, received: boolean, path: string): PlacementVerdict | null {
  if (received) return asOneOf(fields, "placement", PLACEMENT_VERDICTS, path);
  if (fields.placement != null) throw new DecodeError(`${path}.placement`, "null for an archive scene");
  return null;
}

/** A manifest's `reception`: present exactly when its class is `received`. */
export function decodeReception(fields: Fields, received: boolean, path: string): Reception | null {
  const schema = received ? SCHEMA.received : SCHEMA.archive;
  if (fields.schema !== schema) throw new DecodeError(`${path}.schema`, `"${schema}"`);
  if (!received) {
    if ("reception" in fields) throw new DecodeError(`${path}.reception`, "absent from an archive scene");
    return null;
  }
  const reception = asObject(fields.reception, `${path}.reception`);
  const where = `${path}.reception`;
  const observationId = asString(reception, "observation_id", where);
  if (!OBSERVATION_ID.test(observationId)) throw new DecodeError(`${where}.observation_id`, "ob_ and 12 hex digits");
  return {
    stationId: asString(reception, "station_id", where),
    assignmentId: asString(reception, "assignment_id", where),
    observationId,
    revision: asNumber(reception, "revision", where),
    verdict: decodeVerdict(reception.verdict, `${where}.verdict`),
    placement: decodePlacement(reception.placement, `${where}.placement`),
  };
}

/** The placement in one line, its doubt first when there is any. */
export function placementLine(placement: Placement): string {
  return placement.verdict === "unverified"
    ? `Placement unverified: ${placement.reason}. Read its graticule and markers as approximate.`
    : `Consistent with the coastline map: ${placement.reason}.`;
}

/** An offset, or that it was not measured: never a zero for a missing one. */
export function offsetLabel(km: number | null): string {
  return km === null ? "not measured" : `${km.toFixed(1)} km`;
}

/** The reception verdict, or that none was computed. */
export function verdictLabel(verdict: ReceptionVerdict | null): string {
  if (verdict === null) return "not computed yet";
  return `${String(Math.round(verdict.probabilityUsable * 100))}% chance usable, from its ${verdict.route} model (${verdict.method})`;
}
