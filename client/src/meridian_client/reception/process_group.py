"""Bounded shutdown for reception programs started in their own session (D-124)."""

from __future__ import annotations

import contextlib
import logging
import os
import signal
import subprocess


def stop_group(
    process: subprocess.Popen[bytes], signum: signal.Signals, grace_s: float
) -> int | None:
    """Signal the group, reap the leader and kill any remaining helpers.

    The session leader's pid is the group id. Even when the leader has already
    exited, a helper may still hold the device or write to the output directory.
    """
    _signal(process.pid, signum)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=grace_s)
    _signal(process.pid, signal.SIGKILL)
    try:
        return process.wait(timeout=grace_s)
    except subprocess.TimeoutExpired:
        logging.getLogger(__name__).exception(
            "reception process %d did not exit after SIGKILL", process.pid
        )
        return None


def _signal(group: int, signum: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(group, signum)
