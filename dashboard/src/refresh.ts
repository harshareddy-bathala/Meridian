/**
 * D-030's heartbeat interval. Polling faster cannot show anything new, because
 * liveness only changes when a heartbeat arrives or a threshold passes.
 */
export const REFRESH_MS = 30_000;
