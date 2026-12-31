"""Ending the live streams when the platform is told to stop.

uvicorn waits for every open response before it runs the application's own end,
and a live stream never finishes by itself. Left alone, each restart would take
the whole graceful timeout, with stations refused meanwhile (D-410).

Reference: docs/DECISIONS.md D-109, D-410.
"""

from __future__ import annotations

import asyncio
import signal
import threading
from collections.abc import Callable
from types import FrameType

__all__ = ["call_when_stopping"]

Handler = Callable[[int, FrameType | None], object]


def call_when_stopping(act: Callable[[], None]) -> None:
    """Run ``act`` on the event loop at SIGTERM or SIGINT, then stop as before.

    The server's own handler is installed by the time the application starts; it
    still runs, and still decides when to stop. Outside the main thread, where
    Python allows no handler and a test client runs, this does nothing.
    """
    if threading.current_thread() is not threading.main_thread():
        return
    loop = asyncio.get_running_loop()
    for number in (signal.SIGTERM, signal.SIGINT):
        servers = signal.getsignal(number)
        if callable(servers):
            signal.signal(number, _acting_first(loop, act, servers))


def _acting_first(
    loop: asyncio.AbstractEventLoop, act: Callable[[], None], servers: Handler
) -> Handler:
    def handle(number: int, frame: FrameType | None) -> None:
        loop.call_soon_threadsafe(act)
        servers(number, frame)

    return handle
