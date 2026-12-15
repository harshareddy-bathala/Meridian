"""Owner keys: issued at the command line, printed once, stored hashed (D-381).

A key is 32 random bytes, ``secrets.token_urlsafe``, prefixed ``mok_`` so a key
pasted somewhere it should not be is recognisable for what it is. Only its
peppered hash is stored, as a station's bearer token is (D-017): the key is a
long-lived credential, and a read-only copy of the table should not be enough
to confirm a guess. A key is revoked, never deleted.

Nothing about the person holding a key is stored (D-107, option (c)).

Reference: docs/DECISIONS.md D-017, D-107, D-381.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime

from psycopg.rows import class_row

from meridian.registry.pepper_rotation import Peppers
from meridian.store.invites import Connection

__all__ = [
    "KEY_PREFIX",
    "OwnerKey",
    "create_owner_key",
    "find_live_owner_key",
    "list_owner_keys",
    "revoke_owner_key",
]

KEY_PREFIX = "mok_"
"""Marks a Meridian owner key, so one found in a log or a paste is recognised."""


@dataclass(frozen=True, slots=True)
class OwnerKey:
    """One key's row, without its hash."""

    id: int
    station_id: str
    created_at: datetime
    revoked_at: datetime | None


def create_owner_key(
    conn: Connection, peppers: Peppers, station_id: str
) -> tuple[str, OwnerKey]:
    """Issue a key for ``station_id``: the plaintext to print once, and its row.

    Raises:
        LookupError: No station has that id.
    """
    with conn.cursor() as cur:
        cur.execute("select 1 from stations where station_id = %s", (station_id,))
        if cur.fetchone() is None:
            raise LookupError(f"no station {station_id}")
    plaintext = KEY_PREFIX + secrets.token_urlsafe(32)
    with conn.cursor(row_factory=class_row(OwnerKey)) as cur:
        cur.execute(
            """
            insert into owner_keys (station_id, key_sha256) values (%s, %s)
            returning id, station_id, created_at, revoked_at
            """,
            (station_id, peppers.hash(plaintext)),
        )
        row = cur.fetchone()
    assert row is not None
    return plaintext, row


def list_owner_keys(conn: Connection, station_id: str | None = None) -> list[OwnerKey]:
    """Every key, or one station's, oldest first."""
    with conn.cursor(row_factory=class_row(OwnerKey)) as cur:
        cur.execute(
            """
            select id, station_id, created_at, revoked_at from owner_keys
            where %(station)s::text is null or station_id = %(station)s
            order by id
            """,
            {"station": station_id},
        )
        return cur.fetchall()


def revoke_owner_key(conn: Connection, key_id: int) -> bool:
    """Revoke a live key, ending its sessions. ``False`` if none was live."""
    with conn.cursor() as cur:
        cur.execute(
            """
            update owner_keys set revoked_at = now()
            where id = %s and revoked_at is null
            """,
            (key_id,),
        )
        revoked = cur.rowcount == 1
        if revoked:
            cur.execute(
                """
                update owner_sessions
                set ended_at = greatest(now(), created_at)
                where owner_key_id = %s and ended_at is null
                """,
                (key_id,),
            )
    return revoked


def find_live_owner_key(
    conn: Connection, peppers: Peppers, plaintext: str
) -> OwnerKey | None:
    """The live key ``plaintext`` is, under the current pepper or the previous.

    A key found under the previous pepper is rehashed under the current one, as
    a station's token is during a rotation, so a rotation finishes for owners as
    they sign in.
    """
    if not plaintext.startswith(KEY_PREFIX):
        return None
    current = peppers.hash(plaintext)
    previous = peppers.previous_hash(plaintext)
    with conn.cursor(row_factory=class_row(OwnerKey)) as cur:
        cur.execute(
            """
            select id, station_id, created_at, revoked_at from owner_keys
            where key_sha256 = %s and revoked_at is null
            """,
            (current,),
        )
        found = cur.fetchone()
        if found is not None or previous is None:
            return found
        cur.execute(
            """
            update owner_keys set key_sha256 = %s
            where key_sha256 = %s and revoked_at is null
            returning id, station_id, created_at, revoked_at
            """,
            (current, previous),
        )
        return cur.fetchone()
