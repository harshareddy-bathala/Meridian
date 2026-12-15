"""Bench proposal. Check simulated positions through Hamlib on a pseudo-terminal.

Run with firmware/check.sh --hamlib. No hardware or station secrets are used.
"""

from __future__ import annotations

import os
import pty
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

from meridian_client.reception.bench_rotator import BenchRotator
from meridian_client.reception.protocols import CapturePlan


def _unused_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_daemon(daemon: subprocess.Popen[bytes], port: int) -> None:
    deadline = time.monotonic() + 5
    while daemon.poll() is None and time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError:
            time.sleep(0.05)
    message = "rotctld did not start"
    raise RuntimeError(message)


def _check_position(
    plan: CapturePlan, port: int, position: tuple[float, float]
) -> None:
    rotator = BenchRotator(lambda _: position, port=port)
    rotator.prepare(plan)
    rotator.release()
    sys.stdout.write(f"Simulated readback passed {position} degrees\n")


def main() -> None:
    """Link a dedicated model 202 instance to the compiled simulated handler."""
    port = _unused_port()
    with ExitStack() as cleanup:
        master, slave = pty.openpty()
        cleanup.callback(os.close, master)
        cleanup.callback(os.close, slave)
        bench = cleanup.enter_context(
            subprocess.Popen([sys.argv[1]], stdin=master, stdout=master)
        )
        cleanup.callback(bench.kill)
        daemon = cleanup.enter_context(
            subprocess.Popen(
                [
                    "rotctld",
                    "-m",
                    "202",
                    "-s",
                    "9600",
                    "-r",
                    os.ttyname(slave),
                    "-T",
                    "127.0.0.1",
                    "-t",
                    str(port),
                ]
            )
        )
        cleanup.callback(daemon.kill)
        _wait_for_daemon(daemon, port)
        start = datetime(2026, 12, 15, tzinfo=UTC)
        plan = CapturePlan(
            "simulated",
            "example",
            137_100_000,
            "lrpt",
            start,
            start + timedelta(minutes=9),
            Path.cwd(),
        )
        for position in [(35.5, 10.1), (1.2, 0.0), (359.9, 90.0)]:
            _check_position(plan, port, position)


if __name__ == "__main__":
    main()
