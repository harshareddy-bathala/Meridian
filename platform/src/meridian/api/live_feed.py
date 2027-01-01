"""One watch over the store, shared by every open live stream.

A stream tells a reader *which* public view changed, never what it says now, so
the views stay the only way to a figure (D-410). This module is the part that
does not know about HTTP: it takes a function that reads the current marks,
calls it every few seconds while at least one stream is open, and wakes the
streams when an answer differs from the last. A stream costs no query.

**A mark is a short fingerprint of what one view draws on.** A stream remembers
the marks it last sent and compares, so nothing is queued: a slow reader is told
once about any number of changes, and one that reconnects with its last marks is
told exactly what moved while it was away, by whichever worker answers it.

**A watch that cannot read ends its streams.** An open stream says "live", and
a reader told that while the database is unreachable would trust old figures.
Ended, it polls, and the views say themselves what is wrong.

Reference: docs/DECISIONS.md D-202, D-410.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from collections import Counter
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, fields
from typing import Literal, get_args

import psycopg

__all__ = [
    "KEEPALIVE_S",
    "KINDS",
    "MAX_STREAMS",
    "MAX_STREAMS_PER_CLIENT",
    "READ_INTERVAL_S",
    "Kind",
    "LiveFeed",
    "Marks",
    "NoStreamError",
    "fingerprint",
]

_log = logging.getLogger(__name__)

Kind = Literal["stations", "passes", "events", "warnings", "conditions", "tracks"]
"""Which public view to read again."""

KINDS: tuple[Kind, ...] = get_args(Kind)

READ_INTERVAL_S = 5.0
KEEPALIVE_S = 10.0
"""The longest a stream says nothing. A reader that hears nothing for a few of
these knows the connection is dead, which TCP alone may take minutes to say."""

MAX_STREAMS = 200
"""Per worker. The front holds two connections for each, so two workers' worth
is 800 of the 1024 ``deploy/front/nginx.conf`` allows it."""

MAX_STREAMS_PER_CLIENT = 10
"""Per caller's address: a few people behind one router, not a script (D-202)."""

_DIGEST_BYTES = 4
_MARKS_ID = re.compile(rf"[0-9a-f]{{{2 * _DIGEST_BYTES}}}(-[0-9a-f]{{8}}){{5}}")


def fingerprint(*parts: object) -> str:
    """A short digest of ``parts``, the same in every worker and after a restart."""
    text = "\x1f".join(str(part) for part in parts)
    return hashlib.blake2s(text.encode(), digest_size=_DIGEST_BYTES).hexdigest()


@dataclass(frozen=True, slots=True)
class Marks:
    """One fingerprint for each kind, in :data:`KINDS` order."""

    stations: str
    passes: str
    events: str
    warnings: str
    conditions: str
    tracks: str

    @property
    def id(self) -> str:
        """The marks as one string: a stream's event id."""
        return "-".join(getattr(self, one.name) for one in fields(self))

    @classmethod
    def from_id(cls, text: str) -> Marks | None:
        """The marks an event id carries, or ``None`` when it is not one."""
        return cls(*text.split("-")) if _MARKS_ID.fullmatch(text) else None

    def changed_since(self, seen: Marks | None) -> list[Kind]:
        """The kinds that differ from ``seen``: all of them when it is ``None``."""
        return [
            kind
            for kind in KINDS
            if seen is None or getattr(self, kind) != getattr(seen, kind)
        ]


class NoStreamError(Exception):
    """A stream was refused; the message is fit for a reader."""


class _Watch:
    """The marks as last read, and a way to wait for the next change."""

    def __init__(self, marks: Marks) -> None:
        self.marks = marks
        self.has_ended = False
        self.task: asyncio.Task[None] | None = None
        self._moved = asyncio.Event()

    def move(self, marks: Marks) -> None:
        if marks != self.marks:
            self.marks = marks
            self._wake()

    def end(self) -> None:
        self.has_ended = True
        self._wake()

    def next_move(self) -> asyncio.Event:
        """Set at the next change or at the end. Take it before reading marks."""
        return self._moved

    def _wake(self) -> None:
        moved, self._moved = self._moved, asyncio.Event()
        moved.set()


class LiveFeed:
    """The streams open on one worker, and the watch they share.

    Used from one event loop only. ``read`` runs in a thread, because the store
    is synchronous.
    """

    def __init__(
        self,
        read: Callable[[], Marks],
        *,
        interval_s: float = READ_INTERVAL_S,
        keepalive_s: float = KEEPALIVE_S,
    ) -> None:
        """Hold ``read``; nothing is read until a stream opens."""
        self._read = read
        self._interval_s = interval_s
        self._keepalive_s = keepalive_s
        self._open: Counter[str] = Counter()
        self._watch: _Watch | None = None
        self._starting = asyncio.Lock()
        self._is_closed = False

    @property
    def stream_count(self) -> int:
        """How many streams are open."""
        return self._open.total()

    async def join(self, client: str) -> None:
        """Take a place for ``client``; :meth:`leave` must follow.

        Raises:
            NoStreamError: every place is taken, the platform is stopping, or
                the store could not be read.
        """
        if self._is_closed:
            raise NoStreamError("The platform is stopping.")
        if self.stream_count >= MAX_STREAMS:
            raise NoStreamError("Every live stream is taken; poll instead.")
        if self._open[client] >= MAX_STREAMS_PER_CLIENT:
            raise NoStreamError("Too many live streams from one address.")
        self._open[client] += 1
        try:
            await self._ensure_watch()
        except (psycopg.Error, OSError) as refused:
            self.leave(client)
            _log.warning("live stream refused: the store could not be read")
            raise NoStreamError("The live stream has nothing to watch.") from refused
        except BaseException:
            self.leave(client)
            raise

    def leave(self, client: str) -> None:
        """Give the place back. The last to leave ends the watch."""
        self._open[client] -= 1
        if self._open[client] <= 0:
            del self._open[client]
        if not self._open:
            self._end_watch()

    async def changes(
        self, seen: Marks | None, *, is_resumed: bool = False
    ) -> AsyncIterator[tuple[Marks, list[Kind]] | None]:
        """What changed, as it changes, until the watch ends.

        Args:
            seen: The marks the reader last had, when it is reconnecting.
            is_resumed: Whether it is. A reconnecting reader whose marks cannot
                be read has everything to read again; a new one has nothing.

        Yields:
            First the marks now, with what differs from ``seen``; then the marks
            and the kinds that moved, at each change; ``None`` as a keepalive.
        """
        watch = self._watch
        if watch is None or watch.has_ended:
            return
        held = watch.marks
        yield held, held.changed_since(seen) if is_resumed else []
        while not watch.has_ended:
            moved = watch.next_move()
            if watch.marks != held:
                before, held = held, watch.marks
                yield held, held.changed_since(before)
                continue
            try:
                await asyncio.wait_for(moved.wait(), self._keepalive_s)
            except TimeoutError:
                yield None

    def close(self) -> None:
        """End every stream and refuse new ones: the platform is stopping."""
        self._is_closed = True
        self._end_watch()

    async def _ensure_watch(self) -> None:
        async with self._starting:
            if self._watch is None or self._watch.has_ended:
                watch = _Watch(await asyncio.to_thread(self._read))
                watch.task = asyncio.create_task(self._keep_reading(watch))
                self._watch = watch
            if self._is_closed:
                self._end_watch()

    def _end_watch(self) -> None:
        watch, self._watch = self._watch, None
        if watch is not None:
            watch.end()
            if watch.task is not None:
                watch.task.cancel()

    async def _keep_reading(self, watch: _Watch) -> None:
        # Whatever stops the reading ends the streams: none may be left open
        # and silent, saying "live" about a store nobody is reading.
        try:
            while not watch.has_ended:
                await asyncio.sleep(self._interval_s)
                watch.move(await asyncio.to_thread(self._read))
        except (psycopg.Error, OSError):
            _log.warning("live streams ended: the store could not be read")
        finally:
            watch.end()
