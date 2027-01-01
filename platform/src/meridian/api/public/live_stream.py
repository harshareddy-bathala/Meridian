"""``/api/v1/live/stream`` — which public views have changed, as they change.

Server-sent events. Each ``change`` names the views to read again and carries
no figure, so the reads stay the only way to the data. An ``alive`` event every
few seconds of quiet lets a reader tell a silent stream from a dead one, which
a comment line would not: a browser does not show a page those.

A reader that reconnects sends the last id it had, as ``EventSource`` does on
its own, and is told what changed in between. One that is refused, with 503,
polls the reads as it did before there was a stream.

Reference: docs/DECISIONS.md D-093, D-202, D-410.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import cast

from fastapi import APIRouter, FastAPI, Header, Request
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from meridian.api import platform_clock
from meridian.api.live_feed import LiveFeed, Marks, NoStreamError
from meridian.api.public.envelope import UNAVAILABLE, PublicError
from meridian.api.public.live_marks import MarksReader
from meridian.api.public.models.live_stream import LiveChange
from meridian.api.public.reliability import held_reliability_config
from meridian.api.public.window_privacy import floor_minute
from meridian.api.rate_limits import client_address

__all__ = ["RETRY_MS", "marks_source", "router"]

RETRY_MS = 5_000
"""How long a browser waits before it reconnects."""

_HEADERS = {
    # `no-transform`: an edge that compressed the stream would hold it back.
    "Cache-Control": "no-store, no-transform",
    "X-Accel-Buffering": "no",
}
_ALIVE = "event: alive\ndata: {}\n\n"

router = APIRouter()


def marks_source(app: FastAPI) -> Callable[[], Marks]:
    """The function the feed calls, over the application's pool and clock."""
    reader = MarksReader()

    def read() -> Marks:
        config = held_reliability_config(app)
        with app.state.pool.connection() as conn:
            return reader.read(conn, now=platform_clock.utc_now(), config=config)

    return read


class _Stream(StreamingResponse):
    """Gives the caller's place back however the response ends."""

    def __init__(self, content: AsyncIterator[str], leave: Callable[[], None]) -> None:
        super().__init__(content, media_type="text/event-stream", headers=_HEADERS)
        self._leave = leave

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._leave()


@router.get(
    "/live/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "model": LiveChange,
            "content": {"text/event-stream": {}},
            "description": "`change` events, each a LiveChange, and `alive` events.",
        },
        503: {"description": "No stream to be had; poll the reads instead."},
    },
)
async def live_stream(
    request: Request, last_event_id: str | None = Header(default=None)
) -> StreamingResponse:
    """The views that change, named as they change, until either side closes.

    Raises:
        PublicError: ``unavailable`` when every place is taken, the platform is
            stopping, or the store cannot be read.
    """
    feed = cast(LiveFeed, request.app.state.live_feed)
    client = client_address(
        request.scope, request.app.state.settings.client_address_header
    )
    try:
        await feed.join(client)
    except NoStreamError as refused:
        raise PublicError(UNAVAILABLE, str(refused)) from None
    return _Stream(_messages(feed, last_event_id), lambda: feed.leave(client))


async def _messages(feed: LiveFeed, last_event_id: str | None) -> AsyncIterator[str]:
    yield f"retry: {RETRY_MS}\n\n"
    seen = Marks.from_id(last_event_id or "")
    async for change in feed.changes(seen, is_resumed=last_event_id is not None):
        if change is None:
            yield _ALIVE
            continue
        marks, kinds = change
        body = LiveChange(kinds=kinds, at=floor_minute(platform_clock.utc_now()))
        yield f"id: {marks.id}\nevent: change\ndata: {body.model_dump_json()}\n\n"
