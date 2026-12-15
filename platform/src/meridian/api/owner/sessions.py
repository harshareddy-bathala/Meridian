"""Signing in and out, and the session every owner request is read under (D-382).

``POST /owner/v1/session`` takes ``{"key": "mok_…"}`` and the owner header, and
sets ``__Host-meridian_owner``: ``HttpOnly`` so the page's own script cannot read
it, ``Secure`` and ``Path=/`` as the ``__Host-`` prefix requires, so no other
host or path can set or shadow it, and ``SameSite=Strict`` so another site
cannot send it. ``DELETE`` signs out. ``GET`` says whose page this is.

A wrong key and a revoked key are refused with the same words, so the answer
says nothing about which keys exist.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Cookie, Depends, Header, Response

from meridian.api import platform_clock
from meridian.api.dependencies import get_connection, get_settings
from meridian.api.models.owner import SessionAnswer, SignIn
from meridian.api.owner.errors import (
    BAD_REQUEST,
    NO_STORE,
    OWNER_HEADER,
    UNAUTHORIZED,
    OwnerError,
)
from meridian.config import Settings
from meridian.registry.pepper_rotation import Peppers
from meridian.store import owner_keys, owner_sessions
from meridian.store.owner_sessions import SESSION_LIFETIME, OwnerSession
from meridian.store.stations import Connection

__all__ = ["COOKIE", "OWNER_PREFIX", "current_session", "router"]

OWNER_PREFIX = "/owner/v1"
COOKIE = "__Host-meridian_owner"
_REFUSED = "That key does not sign in. Ask the network's operator for a new one."
_SIGNED_OUT = "Not signed in, or the sign-in has ended. Sign in with your key."

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)
"""Out of the published schema: `/openapi.json` is the public API's reference,
which the data page reads and the front keeps (D-369)."""


def require_owner_header(
    marker: Annotated[str | None, Header(alias=OWNER_HEADER)] = None,
) -> None:
    """Refuse a change that does not carry the owner header."""
    if marker != "1":
        raise OwnerError(
            BAD_REQUEST, f"A change must carry the {OWNER_HEADER}: 1 header."
        )


def current_session(
    session_id: Annotated[str | None, Cookie(alias=COOKIE)] = None,
    conn: Connection = Depends(get_connection, scope="function"),
) -> OwnerSession:
    """The signed-in session, or ``unauthorized``."""
    if not session_id:
        raise OwnerError(UNAUTHORIZED, _SIGNED_OUT)
    found = owner_sessions.find_owner_session(
        conn, session_id, now=platform_clock.utc_now()
    )
    if found is None:
        raise OwnerError(UNAUTHORIZED, _SIGNED_OUT)
    return found


@router.post("/session", dependencies=[Depends(require_owner_header)])
def sign_in(
    body: Annotated[SignIn, Body()],
    response: Response,
    conn: Connection = Depends(get_connection, scope="function"),
    settings: Settings = Depends(get_settings),
) -> SessionAnswer:
    """Exchange a live key for a session cookie."""
    peppers = Peppers(settings.token_hash_pepper, settings.token_hash_pepper_previous)
    key = owner_keys.find_live_owner_key(conn, peppers, body.key.strip())
    if key is None:
        raise OwnerError(UNAUTHORIZED, _REFUSED)
    session_id, session = owner_sessions.open_owner_session(
        conn, key.id, now=platform_clock.utc_now()
    )
    response.headers.update(NO_STORE)
    response.set_cookie(
        COOKIE,
        session_id,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return SessionAnswer(station_id=session.station_id, expires_at=session.expires_at)


@router.get("/session")
def whose(
    response: Response, session: OwnerSession = Depends(current_session)
) -> SessionAnswer:
    """The signed-in station and when the sign-in ends."""
    response.headers.update(NO_STORE)
    return SessionAnswer(station_id=session.station_id, expires_at=session.expires_at)


@router.delete(
    "/session", status_code=204, dependencies=[Depends(require_owner_header)]
)
def sign_out(
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=COOKIE)] = None,
    conn: Connection = Depends(get_connection, scope="function"),
) -> None:
    """End the session and clear the cookie; signing out twice is fine."""
    if session_id:
        owner_sessions.end_owner_session(conn, session_id, now=platform_clock.utc_now())
    response.headers.update(NO_STORE)
    response.delete_cookie(
        COOKIE, path="/", secure=True, httponly=True, samesite="strict"
    )
