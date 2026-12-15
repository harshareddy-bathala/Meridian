"""Receive unsigned interleaved I/Q with the rtl_sdr command (D-395).

Only the child touches the radio. Its stdout goes straight to a new recording,
so neither the heartbeat loop nor a pipe has to keep up with the sample rate.
A running process alone is insufficient evidence for a listening heartbeat.
"""

from __future__ import annotations

import atexit
import signal
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from meridian_client.reception.process_group import stop_group
from meridian_client.reception.protocols import (
    BYTES_PER_SAMPLE,
    CapturePlan,
    CaptureRefusedError,
    Recording,
    StationClocks,
    Tuning,
    first_sample_at,
)

DEFAULT_RATE_HZ = 1_024_000
_START_TIMEOUT_S = 3.0
_STOP_GRACE_S = 1.0
_STALL_S = 3.0
_SAMPLE_BYTES = BYTES_PER_SAMPLE["u8"]


@dataclass(slots=True)
class _Capture:
    process: subprocess.Popen[bytes]
    tuning: Tuning
    size: int
    last_growth: float
    interrupted: bool = False


class RtlSdrReceiver:
    """One RTL-SDR with automatic gain. Start only after tuning and sample flow."""

    hears_the_sky = True

    def __init__(
        self, clocks: StationClocks, *, sample_rate_hz: int = DEFAULT_RATE_HZ
    ) -> None:
        """Hold the configured rate. The assignment supplies the frequency."""
        if sample_rate_hz <= 0:
            raise ValueError("rtl_sdr needs a positive sample rate")
        self._clocks = clocks
        self._rate = sample_rate_hz
        self._capture: _Capture | None = None

    def start(self, plan: CapturePlan) -> Tuning:
        """Launch rtl_sdr and wait at most a few seconds for its first samples.

        Raises:
            CaptureRefusedError: An existing capture, a device that did not
                start or a tuning the program did not confirm.
            OSError: The recording, log or executable could not be opened.
        """
        if self._capture is not None:
            raise CaptureRefusedError("rtl_sdr is already capturing")
        folder = plan.folder.absolute()
        folder.mkdir(parents=True, exist_ok=True)
        tuning = Tuning(
            plan.centre_freq_hz, self._rate, None, folder / "recording.u8", "u8"
        )
        log = folder / "receiver.stderr.log"
        with tuning.recording_path.open("xb") as raw, log.open("wb") as stderr:
            process = subprocess.Popen(
                ["rtl_sdr", "-f", str(plan.centre_freq_hz), "-s", str(self._rate), "-"],
                stdin=subprocess.DEVNULL,
                stdout=raw,
                stderr=stderr,
                shell=False,
                start_new_session=True,
                cwd=folder,
            )
        try:
            size = _started(process, tuning, log)
            self._capture = _Capture(process, tuning, size, self._clocks.monotonic())
            atexit.register(self._shutdown)
        except BaseException:
            stop_group(process, signal.SIGINT, _STOP_GRACE_S)
            raise
        return tuning

    def alive(self) -> bool:
        """A child exit or a stalled stream ends listening for this pass."""
        capture = self._capture
        if capture is None or capture.interrupted:
            return False
        if capture.process.poll() is not None or not self._flowing(capture):
            capture.interrupted = True
        return not capture.interrupted

    def _flowing(self, capture: _Capture) -> bool:
        try:
            size = capture.tuning.recording_path.stat().st_size
        except OSError:
            return False
        if size < capture.size:
            return False
        now = self._clocks.monotonic()
        if size > capture.size:
            capture.size, capture.last_growth = size, now
        return now - capture.last_growth < _STALL_S

    def stop(self) -> Recording:
        """Interrupt the process group, then count complete samples on disk.

        Raises:
            RuntimeError: No capture was started.
        """
        capture = self._capture
        if capture is None:
            raise RuntimeError("stop() with no capture running")
        flowing = self.alive()
        stopped_at = self._clocks.wall()
        status = stop_group(capture.process, signal.SIGINT, _STOP_GRACE_S)
        atexit.unregister(self._shutdown)
        self._capture = None
        tuning = capture.tuning
        interrupted = not flowing or status not in (0, -signal.SIGINT)
        try:
            info = tuning.recording_path.stat()
        except OSError:
            count, interrupted = 0, True
        else:
            count, partial = divmod(info.st_size, _SAMPLE_BYTES)
            interrupted |= bool(partial) or count == 0
            if not flowing:
                stopped_at = min(stopped_at, datetime.fromtimestamp(info.st_mtime, UTC))
        return Recording(
            path=tuning.recording_path,
            sample_rate_hz=self._rate,
            sample_format=tuning.sample_format,
            centre_freq_hz=tuning.centre_freq_hz,
            sample_count=count,
            first_sample_at=first_sample_at(stopped_at, count, self._rate),
            stopped_at=stopped_at,
            gain_db=tuning.gain_db,
            interrupted=interrupted,
        )

    def _shutdown(self) -> None:
        """On a normal client exit leave the capturing manifest for recovery."""
        if self._capture is not None:
            stop_group(self._capture.process, signal.SIGINT, _STOP_GRACE_S)


def _started(process: subprocess.Popen[bytes], tuning: Tuning, log: Path) -> int:
    """Refuse a wrong tune even if rtl_sdr keeps producing samples.

    Samples can reach the file before both confirmations reach the log, on a
    slow host, so the log is read again until the deadline rather than once. A
    confirmation that names another frequency or rate refuses at once.
    """
    wanted = (
        f"Tuned to {tuning.centre_freq_hz} Hz.".encode(),
        f"Sampling at {tuning.sample_rate_hz} S/s.".encode(),
    )
    deadline = time.monotonic() + _START_TIMEOUT_S
    while time.monotonic() < deadline and process.poll() is None:
        size = tuning.recording_path.stat().st_size
        if size >= _SAMPLE_BYTES:
            # A split stderr write can end halfway through the right frequency.
            # Only complete lines are evidence for or against the tune.
            lines = log.read_bytes().rpartition(b"\n")[0].splitlines()
            if _contradicted(lines, wanted):
                break
            if all(one in lines for one in wanted) and process.poll() is None:
                return size
        time.sleep(0.02)
    raise CaptureRefusedError(
        "rtl_sdr did not confirm tuning and start recording, see receiver.stderr.log"
    )


def _contradicted(lines: list[bytes], wanted: tuple[bytes, ...]) -> bool:
    """Whether rtl_sdr confirmed a tune or a rate other than the one asked for."""
    for line in lines:
        for expected in wanted:
            prefix = expected.rsplit(b" ", 2)[0]
            if line.startswith(prefix + b" ") and line != expected:
                return True
    return False
