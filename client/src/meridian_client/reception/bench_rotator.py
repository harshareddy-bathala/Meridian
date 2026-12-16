"""Bench proposal for a simulated rotator behind local Hamlib (D-401).

The caller supplies one position for a capture. This checks one instantaneous
simulated set and readback, with no tracking loop, orbit calculation or live
station configuration. Hamlib owns the serial link and the rotator protocol.

Reference: docs/DECISIONS.md D-126, D-401, firmware/README.md.
"""

from __future__ import annotations

import logging
import socket
import time
from collections.abc import Callable

from meridian_client.reception.protocols import CapturePlan, CaptureRefusedError

__all__ = ["BenchRotator"]

_LOG = logging.getLogger(__name__)
_MAX_LINE_BYTES = 32
_FULL_TURN_DEG = 360
_ZENITH_DEG = 90
_TIMEOUT_S = 1.0
_READBACK_TOLERANCE_DEG = 0.05
"""Half of EasyComm II's tenth of a degree. rotctld stores the angle as a float
and prints it with ``%.2f`` today; a build that prints more digits must not turn
a correct readback into a refusal."""


def _line(peer: socket.socket, deadline: float) -> bytes:
    """Read one small Hamlib reply within the original command deadline."""
    answer = bytearray()
    while len(answer) < _MAX_LINE_BYTES:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        peer.settimeout(remaining)
        byte = peer.recv(1)
        if not byte:
            break
        if byte == b"\n":
            return bytes(answer).removesuffix(b"\r")
        answer.extend(byte)
    message = "incomplete or oversized rotctld reply"
    raise ValueError(message)


def _acknowledge(peer: socket.socket, command: bytes) -> None:
    """Send a set or stop request and require Hamlib's success code."""
    deadline = time.monotonic() + _TIMEOUT_S
    peer.settimeout(_TIMEOUT_S)
    peer.sendall(command)
    if _line(peer, deadline) != b"RPRT 0":
        message = "rotctld refused the simulated position or stop"
        raise ValueError(message)


def _read_position(peer: socket.socket) -> tuple[float, float]:
    """Read the simulated azimuth and elevation in degrees."""
    deadline = time.monotonic() + _TIMEOUT_S
    peer.settimeout(_TIMEOUT_S)
    peer.sendall(b"p\n")
    return float(_line(peer, deadline)), float(_line(peer, deadline))


class BenchRotator:
    """Opt-in RotatorController proposal for a dedicated simulated bench.

    Args:
        pointing: A local lookup of (azimuth_deg, elevation_deg) for the plan.
            Raise ValueError if there is no position for this plan. Anything
            it raises refuses the capture.
        port: The dedicated loopback rotctld port. No live station default.
    """

    def __init__(
        self,
        pointing: Callable[[CapturePlan], tuple[float, float]],
        *,
        port: int,
    ) -> None:
        """Keep the injected lookup without opening a connection."""
        self._pointing = pointing
        self._port = port
        self._peer: socket.socket | None = None

    def prepare(self, plan: CapturePlan) -> None:
        """Check one simulated position, refusing the capture on disagreement."""
        if self._peer is not None:
            message = "simulated rotator is still in use"
            raise CaptureRefusedError(message)
        try:
            position = self._pointing(plan)
        except Exception as exc:
            # The lookup is the caller's code. Whatever it raises, the capture
            # is refused and the station goes on: a bug in it is not a crash.
            message = f"no simulated position for this capture ({exc!r})"
            raise CaptureRefusedError(message) from exc
        try:
            self._point(*position)
        except (OSError, ValueError, OverflowError, TypeError) as exc:
            self.release()
            message = f"simulated rotator unavailable ({exc})"
            raise CaptureRefusedError(message) from exc

    def _point(self, az_deg: float, el_deg: float) -> None:
        """Require a complete readback at EasyComm II's tenth-degree resolution."""
        if not (0 <= az_deg <= _FULL_TURN_DEG and 0 <= el_deg <= _ZENITH_DEG):
            message = "position outside the simulated bench limits"
            raise ValueError(message)
        target = (round(az_deg, 1), round(el_deg, 1))
        self._peer = socket.create_connection(
            ("127.0.0.1", self._port), timeout=_TIMEOUT_S
        )
        command = f"P {target[0]:.1f} {target[1]:.1f}\n"
        _acknowledge(self._peer, command.encode("ascii"))
        az_read, el_read = _read_position(self._peer)
        if not (
            abs(az_read - target[0]) <= _READBACK_TOLERANCE_DEG
            and abs(el_read - target[1]) <= _READBACK_TOLERANCE_DEG
        ):
            message = "simulated position readback disagrees"
            raise ValueError(message)

    def release(self) -> None:
        """Stop once and close, even if the bench went away during capture."""
        peer, self._peer = self._peer, None
        if peer is None:
            return
        try:
            with peer:
                _acknowledge(peer, b"S\n")
        except (OSError, ValueError) as exc:
            _LOG.warning("Simulated rotator stop unconfirmed (%s)", exc)
