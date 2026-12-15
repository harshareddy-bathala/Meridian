"""An owner's maintenance windows: list, declare, withdraw (D-384, D-385).

Declaring and withdrawing are changes, so each needs the owner header as well
as the session (D-382). The window's bounds are checked here, before the
database's own checks, so an owner is told what was wrong in words rather than
a constraint name.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Response

from meridian.api import platform_clock
from meridian.api.dependencies import get_connection
from meridian.api.models.owner import DeclareWindow, OwnerWindow
from meridian.api.owner.errors import BAD_REQUEST, NO_STORE, NOT_FOUND, OwnerError
from meridian.api.owner.sessions import (
    OWNER_PREFIX,
    current_session,
    require_owner_header,
)
from meridian.store.maintenance import (
    MaintenanceWindow,
    declare_window,
    find_standing_windows,
    withdraw_window,
)
from meridian.store.owner_sessions import OwnerSession
from meridian.store.stations import Connection

__all__ = ["LONGEST", "SOONEST_AHEAD", "router"]

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)

LONGEST = timedelta(days=14)
"""As the table holds it: longer is a station leaving, an operator's matter."""

SOONEST_AHEAD = timedelta(days=90)
"""How far ahead a window may start: past that, plans change before it does."""

_LISTED_AHEAD = SOONEST_AHEAD + LONGEST


def _answer(window: MaintenanceWindow) -> OwnerWindow:
    return OwnerWindow(
        id=window.id,
        starts_at=window.starts_at,
        ends_at=window.ends_at,
        declared_at=window.declared_at,
        withdrawn_at=window.withdrawn_at,
    )


def _check(body: DeclareWindow, now: datetime) -> None:
    """Refuse a window that is backwards, over, too long or too far ahead."""
    if body.starts_at.tzinfo is None or body.ends_at.tzinfo is None:
        message = "Give both times with a UTC offset."
    elif body.ends_at <= body.starts_at:
        message = "A window must end after it starts."
    elif body.ends_at <= now:
        message = "That window has already ended."
    elif body.ends_at - body.starts_at > LONGEST:
        message = "A window may last at most 14 days."
    elif body.starts_at - now > SOONEST_AHEAD:
        message = "A window may start at most 90 days ahead."
    else:
        return
    raise OwnerError(BAD_REQUEST, message)


@router.get("/station/maintenance")
def own_windows(
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[OwnerWindow]:
    """Every standing window that has not yet ended, earliest first."""
    now = platform_clock.utc_now()
    windows = find_standing_windows(conn, session.station_id, now, now + _LISTED_AHEAD)
    response.headers.update(NO_STORE)
    return [_answer(one) for one in windows]


@router.post(
    "/station/maintenance",
    status_code=201,
    dependencies=[Depends(require_owner_header)],
)
def declare(
    body: DeclareWindow,
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> OwnerWindow:
    """Declare the station away; its work in the window not yet begun is revoked."""
    now = platform_clock.utc_now()
    _check(body, now)
    window = declare_window(
        conn,
        station_id=session.station_id,
        owner_key_id=session.owner_key_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        now=now,
    )
    response.headers.update(NO_STORE)
    return _answer(window)


@router.delete(
    "/station/maintenance/{window_id}",
    status_code=204,
    dependencies=[Depends(require_owner_header)],
)
def withdraw(
    window_id: int,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> Response:
    """Withdraw a standing window; the next scheduling round gives its passes back."""
    if not withdraw_window(
        conn,
        station_id=session.station_id,
        window_id=window_id,
        now=platform_clock.utc_now(),
    ):
        raise OwnerError(NOT_FOUND, "No standing window of this station has that id.")
    return Response(status_code=204, headers=NO_STORE)
