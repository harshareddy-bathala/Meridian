"""The watch behind the live streams, over a store that is a variable.

Pins what a stream may be trusted for: it names each change once however slowly
it is read, a reconnecting reader hears what it missed, nobody listening means
nothing is read, a store that stops answering ends every stream rather than
leaving it silent, and places are bounded and given back (D-202, D-410).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace

import psycopg
import pytest

from meridian.api.live_feed import (
    KINDS,
    MAX_STREAMS,
    MAX_STREAMS_PER_CLIENT,
    LiveFeed,
    Marks,
    NoStreamError,
    fingerprint,
)

FIRST = Marks(*(fingerprint(kind, 1) for kind in KINDS))
WAIT_S = 2.0


class Store:
    """What the feed reads: the marks held, or a failure."""

    def __init__(self) -> None:
        self.marks = FIRST
        self.is_down = False
        self.reads = 0

    def read(self) -> Marks:
        self.reads += 1
        if self.is_down:
            raise psycopg.OperationalError("no database")
        return self.marks

    def touch(self, *kinds: str) -> None:
        self.marks = replace(
            self.marks, **{kind: fingerprint(kind, self.reads, "new") for kind in kinds}
        )


def feed_over(store: Store, keepalive_s: float = WAIT_S) -> LiveFeed:
    return LiveFeed(store.read, interval_s=0.01, keepalive_s=keepalive_s)


def test_a_new_stream_starts_with_nothing_changed_and_then_names_each_change() -> None:
    async def scenario() -> None:
        store = Store()
        feed = feed_over(store)
        await feed.join("a")
        changes = feed.changes(None)
        assert await anext(changes) == (FIRST, [])

        store.touch("warnings", "events")
        change = await asyncio.wait_for(anext(changes), WAIT_S)
        assert change == (store.marks, ["events", "warnings"])
        feed.leave("a")

    asyncio.run(scenario())


def test_a_slow_reader_is_told_once_about_several_changes() -> None:
    async def scenario() -> None:
        store = Store()
        feed = feed_over(store)
        await feed.join("a")
        changes = feed.changes(None)
        await anext(changes)
        for kind in ("tracks", "stations"):
            store.touch(kind)
            await asyncio.sleep(0.05)

        change = await asyncio.wait_for(anext(changes), WAIT_S)
        assert change is not None
        assert change[1] == ["stations", "tracks"]
        feed.leave("a")

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("last_id", "expected"),
    [
        (FIRST.id, []),
        (replace(FIRST, passes=fingerprint("older")).id, ["passes"]),
        ("not-an-id", list(KINDS)),
        ("'; drop table stations", list(KINDS)),
    ],
)
def test_a_reconnecting_reader_hears_what_it_missed(
    last_id: str, expected: list[str]
) -> None:
    async def scenario() -> None:
        feed = feed_over(Store())
        await feed.join("a")
        first = await anext(feed.changes(Marks.from_id(last_id), is_resumed=True))
        assert first == (FIRST, expected)
        feed.leave("a")

    asyncio.run(scenario())


def test_quiet_is_broken_by_a_keepalive() -> None:
    async def scenario() -> None:
        feed = feed_over(Store(), keepalive_s=0.02)
        await feed.join("a")
        changes = feed.changes(None)
        await anext(changes)
        assert await asyncio.wait_for(anext(changes), WAIT_S) is None
        feed.leave("a")

    asyncio.run(scenario())


def test_streams_share_one_watch_and_the_last_to_leave_stops_it() -> None:
    async def scenario() -> None:
        store = Store()
        feed = LiveFeed(store.read, interval_s=0.05)
        assert store.reads == 0
        await asyncio.gather(*(feed.join(f"reader-{n}") for n in range(20)))
        assert store.reads == 1

        for n in range(20):
            feed.leave(f"reader-{n}")
        await asyncio.sleep(0.15)
        assert store.reads == 1
        assert feed.stream_count == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("stop", ["store", "close"])
def test_every_stream_ends_when_there_is_nothing_to_watch(stop: str) -> None:
    async def scenario() -> None:
        store = Store()
        feed = feed_over(store)
        await feed.join("a")
        changes = feed.changes(None)
        await anext(changes)
        if stop == "store":
            store.is_down = True
        else:
            feed.close()
        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(anext(changes), WAIT_S)
        feed.leave("a")

        with pytest.raises(NoStreamError):
            await feed.join("a")
        assert feed.stream_count == 0

    asyncio.run(scenario())


def test_a_stream_opens_again_once_the_store_answers() -> None:
    async def scenario() -> None:
        store = Store()
        store.is_down = True
        feed = feed_over(store)
        with pytest.raises(NoStreamError):
            await feed.join("a")
        store.is_down = False
        await feed.join("a")
        assert await anext(feed.changes(None)) == (FIRST, [])
        feed.leave("a")

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("places", "name"),
    [
        (MAX_STREAMS_PER_CLIENT, lambda _: "one"),
        (MAX_STREAMS, lambda n: f"reader-{n}"),
    ],
)
def test_places_are_bounded_and_given_back(
    places: int, name: Callable[[int], str]
) -> None:
    async def scenario() -> None:
        feed = feed_over(Store())
        for n in range(places):
            await feed.join(name(n))
        with pytest.raises(NoStreamError):
            await feed.join(name(0))
        feed.leave(name(0))
        await feed.join(name(0))
        feed.close()

    asyncio.run(scenario())
