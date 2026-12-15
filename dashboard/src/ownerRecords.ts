// What an owner reads about their station's history: the reports written for
// it and its diagnosed losses, unrounded (D-383).

import { asNullableString, asNumber, asObject, asString, DecodeError } from "./decode";

export interface OwnerReport {
  id: number;
  kind: string;
  queuedAt: string;
  state: string;
  subject: string | null;
  body: string | null;
}

export interface OwnerLoss {
  diagnosisId: number;
  assignmentId: string;
  satelliteId: string;
  windowStart: string;
  cause: string;
  classification: string;
  tested: { cause: string; fired: boolean }[];
}

export const RECEPTIONS_CSV = "/owner/v1/station/receptions.csv";

function list(body: unknown, path: string): unknown[] {
  if (!Array.isArray(body)) {
    throw new DecodeError(path, "an array");
  }
  return body;
}

export function decodeReports(body: unknown): OwnerReport[] {
  return list(body, "reports").map((one, index) => {
    const path = `reports[${String(index)}]`;
    const fields = asObject(one, path);
    return {
      id: asNumber(fields, "id", path),
      kind: asString(fields, "kind", path),
      queuedAt: asString(fields, "queued_at", path),
      state: asString(fields, "state", path),
      subject: asNullableString(fields, "subject", path),
      body: asNullableString(fields, "body", path),
    };
  });
}

export function decodeLosses(body: unknown): OwnerLoss[] {
  return list(body, "losses").map((one, index) => {
    const path = `losses[${String(index)}]`;
    const fields = asObject(one, path);
    return {
      diagnosisId: asNumber(fields, "diagnosis_id", path),
      assignmentId: asString(fields, "assignment_id", path),
      satelliteId: asString(fields, "satellite_id", path),
      windowStart: asString(fields, "window_start", path),
      cause: asString(fields, "cause", path),
      classification: asString(fields, "classification", path),
      tested: list(fields.tested, `${path}.tested`).map((test, at) => {
        const held = asObject(test, `${path}.tested[${String(at)}]`);
        return { cause: asString(held, "cause", `${path}.tested[${String(at)}]`), fired: held.fired === true };
      }),
    };
  });
}
