"""Owner sessions: a browser's sign-in, held only as a hash (D-382).

A session id is 32 random bytes, sent once in a cookie the page cannot read.
Only its unpeppered SHA-256 is stored, as an invite's is: a session is
short-lived, so the pepper that protects a long-lived key buys nothing here. A
session is good until it expires, until its owner signs out, or until its key
is revoked, whichever comes first, and the reader checks all three on every
request rather than trusting a row that might be stale.

Reference: docs/DECISIONS.md D-381, D-382.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from psycopg.rows import class_row

from meridian.store.invites import Connection

__all__ = [
    "SESSION_LIFETIME",
    "OwnerSession",
    "end_owner_session",
    "find_owner_session",
    "open_owner_session",
]

SESSION_LIFETIME = timedelta(hours=12)
"""How long a sign-in lasts. Absolute, never extended by use: an owner signs in
once a working day, and a cookie lifted from a shared machine stops working the
same evening."""


@dataclass(frozen=True, slots=True)
class OwnerSession:
    """A live session, and the station its key is bound to."""

    owner_key_id: int
    station_id: str
    expires_at: datetime


def _digest(session_id: str) -> bytes:
    return hashlib.sha256(session_id.encode("ascii")).digest()


def open_owner_session(
    conn: Connection, owner_key_id: int, *, now: datetime
) -> tuple[str, OwnerSession]:
    """A new session for a live key: the id for the cookie, and the session."""
    session_id = secrets.token_urlsafe(32)
    with conn.cursor(row_factory=class_row(OwnerSession)) as cur:
        cur.execute(
            """
            with opened as (
                insert into owner_sessions
                    (session_sha256, owner_key_id, created_at, expires_at)
                values (%(digest)s, %(key)s, %(now)s, %(expires)s)
                returning owner_key_id, expires_at
            )
            select opened.owner_key_id, owner_keys.station_id, opened.expires_at
            from opened join owner_keys on owner_keys.id = opened.owner_key_id
            """,
            {
                "digest": _digest(session_id),
                "key": owner_key_id,
                "now": now,
                "expires": now + SESSION_LIFETIME,
            },
        )
        session = cur.fetchone()
    assert session is not None
    return session_id, session


def find_owner_session(
    conn: Connection, session_id: str, *, now: datetime
) -> OwnerSession | None:
    """The session ``session_id`` names, if it is unexpired, open and its key live."""
    try:
        digest = _digest(session_id)
    except UnicodeEncodeError:
        return None
    with conn.cursor(row_factory=class_row(OwnerSession)) as cur:
        cur.execute(
            """
            select owner_sessions.owner_key_id, owner_keys.station_id,
                   owner_sessions.expires_at
            from owner_sessions
            join owner_keys on owner_keys.id = owner_sessions.owner_key_id
            where owner_sessions.session_sha256 = %s
              and owner_sessions.ended_at is null
              and owner_sessions.expires_at > %s
              and owner_keys.revoked_at is null
            """,
            (digest, now),
        )
        return cur.fetchone()


def end_owner_session(conn: Connection, session_id: str, *, now: datetime) -> None:
    """Sign out: end the session, if it is still open. Ending one twice is fine."""
    try:
        digest = _digest(session_id)
    except UnicodeEncodeError:
        return
    with conn.cursor() as cur:
        cur.execute(
            """
            update owner_sessions set ended_at = %s
            where session_sha256 = %s and ended_at is null
            """,
            (now, digest),
        )
