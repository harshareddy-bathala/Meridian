import { describe, expect, it } from "vitest";

import { decodeLosses, decodeReports } from "./ownerRecords";

describe("owner records", () => {
  it("keeps a report whose words can no longer be rendered, saying so with nulls", () => {
    const [report] = decodeReports([
      { id: 4, kind: "pass", queued_at: "2026-12-15T06:00:00Z", state: "sent", simulated: false, subject: null, body: null },
    ]);

    expect(report?.subject).toBeNull();
    expect(report?.body).toBeNull();
  });

  it("reads every cause tested, fired or not", () => {
    const [loss] = decodeLosses([
      {
        diagnosis_id: 9,
        assignment_id: "as_1",
        satellite_id: "norad:57166",
        window_start: "2026-12-15T06:04:17Z",
        window_end: "2026-12-15T06:15:17Z",
        classification: "signal_no_decode",
        cause: "obstruction",
        tested: [
          { cause: "obstruction", fired: true, support: 0.734512 },
          { cause: "interference", fired: false },
        ],
        method: "diagnosis-1",
        computed_at: "2026-12-15T07:00:00Z",
        simulated: true,
      },
    ]);

    expect(loss?.tested).toEqual([
      { cause: "obstruction", fired: true },
      { cause: "interference", fired: false },
    ]);
  });
});
