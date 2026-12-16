"""A simulated bench cannot silently accept a missing or stale position (D-401)."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from meridian_client.reception.bench_rotator import BenchRotator
from meridian_client.reception.protocols import CapturePlan, CaptureRefusedError


@pytest.fixture
def plan(tmp_path: Path) -> CapturePlan:
    now = datetime(2026, 12, 15, tzinfo=UTC)
    return CapturePlan(
        "simulated",
        "example",
        137_100_000,
        "lrpt",
        now,
        now + timedelta(minutes=9),
        tmp_path,
    )


@pytest.fixture
def connect() -> Iterator[MagicMock]:
    with patch.object(socket, "create_connection") as mocked:
        yield mocked


def simulated() -> BenchRotator:
    return BenchRotator(lambda _: (43.24, 12.69), port=4533)


def test_one_pair_per_capture_and_one_stop(
    plan: CapturePlan, connect: MagicMock
) -> None:
    lookup = MagicMock(return_value=(43.24, 12.69))
    rotator = BenchRotator(lookup, port=4540)
    client, peer = socket.socketpair()
    with peer:
        peer.settimeout(1)
        connect.return_value = client
        peer.sendall(b"RPRT 0\n43.20\r\n12.70\nRPRT 0\n")
        rotator.prepare(plan)
        with pytest.raises(CaptureRefusedError, match="still in use"):
            rotator.prepare(plan)
        rotator.release()
        rotator.release()
        lookup.assert_called_once_with(plan)
        connect.assert_called_once_with(("127.0.0.1", 4540), timeout=1.0)
        with peer.makefile("rb") as commands:
            assert commands.read() == b"P 43.2 12.7\np\nS\n"


@pytest.mark.parametrize(
    "target", [(-1, 0), (361, 0), (0, -1), (0, 91), (float("nan"), float("inf"))]
)
def test_bad_target_never_connects(
    plan: CapturePlan, connect: MagicMock, target: tuple[float, float]
) -> None:
    with pytest.raises(CaptureRefusedError, match="limits"):
        BenchRotator(lambda _: target, port=4533).prepare(plan)
    connect.assert_not_called()


@pytest.mark.parametrize(
    "reply",
    [
        b"RPRT -1\n",
        b"RPRT 0\nRPRT -1\n",
        b"RPRT 0\n43.2\n11.0\n",
        b"RPRT 0\n43.2\nnan\n",
        b"RPRT 0\n43.2",
        b"0" * 50,
        b"",
    ],
)
def test_refusal_closes_connection(
    plan: CapturePlan, connect: MagicMock, reply: bytes
) -> None:
    client, peer = socket.socketpair()
    with peer:
        connect.return_value = client
        peer.sendall(reply)
        peer.shutdown(socket.SHUT_WR)
        with pytest.raises(CaptureRefusedError):
            simulated().prepare(plan)
        assert client.fileno() == -1


def test_connection_failure_refuses_capture(
    plan: CapturePlan, connect: MagicMock
) -> None:
    connect.side_effect = TimeoutError
    with pytest.raises(CaptureRefusedError):
        simulated().prepare(plan)


def test_failed_stop_is_visible_and_releases_bench(
    plan: CapturePlan, connect: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    rotator = simulated()
    for stop in [b"RPRT -1\n", b"RPRT 0\n"]:
        client, peer = socket.socketpair()
        with peer:
            connect.return_value = client
            peer.sendall(b"RPRT 0\n43.20\n12.70\n" + stop)
            rotator.prepare(plan)
            rotator.release()
            assert client.fileno() == -1
    assert caplog.text.count("stop unconfirmed") == 1


@pytest.mark.parametrize("readback", [b"43.200000\n12.700000\n", b"43.24\n12.66\n"])
def test_readback_within_half_a_tenth_is_accepted(
    plan: CapturePlan, connect: MagicMock, readback: bytes
) -> None:
    """A rotctld that prints more digits, or rounds its float, still agrees."""
    client, peer = socket.socketpair()
    with peer:
        connect.return_value = client
        peer.sendall(b"RPRT 0\n" + readback + b"RPRT 0\n")
        rotator = simulated()
        rotator.prepare(plan)
        rotator.release()


def test_readback_beyond_half_a_tenth_is_refused(
    plan: CapturePlan, connect: MagicMock
) -> None:
    client, peer = socket.socketpair()
    with peer:
        connect.return_value = client
        peer.sendall(b"RPRT 0\n43.26\n12.70\n")
        with pytest.raises(CaptureRefusedError, match="disagrees"):
            simulated().prepare(plan)
        assert client.fileno() == -1


@pytest.mark.parametrize("error", [KeyError("plan"), RuntimeError("bug")])
def test_any_lookup_failure_refuses_without_connecting(
    plan: CapturePlan, connect: MagicMock, error: Exception
) -> None:
    def lookup(_: CapturePlan) -> tuple[float, float]:
        raise error

    with pytest.raises(CaptureRefusedError, match="no simulated position"):
        BenchRotator(lookup, port=4533).prepare(plan)
    connect.assert_not_called()
