"""Maintenance windows an owner declared.

Written by the owner surface, read by the scheduler and by reliability.

A window that has been withdrawn is kept, with when it was withdrawn, so a
schedule made while it stood can still be explained. Readers take only the
windows standing at the time they ask about.

Reference: docs/DECISIONS.md D-384, D-385.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from psycopg.rows import class_row

from meridian.store.invites import Connection

__all__ = [
    "MaintenanceWindow",
    "declare_window",
    "find_standing_windows",
    "overlaps",
    "withdraw_window",
]


@dataclass(frozen=True, slots=True)
class MaintenanceWindow:
    """One declared window."""

    id: int
    station_id: str
    starts_at: datetime
    ends_at: datetime
    declared_at: datetime
    withdrawn_at: datetime | None


_COLUMNS = "id, station_id, starts_at, ends_at, declared_at, withdrawn_at"


def find_standing_windows(
    conn: Connection, station_id: str, start: datetime, end: datetime
) -> list[MaintenanceWindow]:
    """The windows not withdrawn that overlap ``[start, end)``, earliest first."""
    with conn.cursor(row_factory=class_row(MaintenanceWindow)) as cur:
        cur.execute(
            f"select {_COLUMNS} from maintenance_windows"
            " where station_id = %s and withdrawn_at is null"
            " and starts_at < %s and ends_at > %s order by starts_at, id",
            (station_id, end, start),
        )
        return cur.fetchall()


def overlaps(windows: list[MaintenanceWindow], start: datetime, end: datetime) -> bool:
    """Whether ``[start, end)`` touches any of ``windows``."""
    return any(one.starts_at < end and one.ends_at > start for one in windows)


def declare_window(  # noqa: PLR0913 — keyword-only, one per column
    conn: Connection,
    *,
    station_id: str,
    owner_key_id: int,
    starts_at: datetime,
    ends_at: datetime,
    now: datetime,
) -> MaintenanceWindow:
    """Record a window, and take back the station's work in it not yet begun.

    One transaction: a window that stood without its revocations would leave the
    station holding passes its owner said it would miss (D-385). The table's
    checks refuse a window that ends first or is too long.
    """
    with (
        conn.transaction(),
        conn.cursor(row_factory=class_row(MaintenanceWindow)) as cur,
    ):
        cur.execute(
            "insert into maintenance_windows"
            " (station_id, starts_at, ends_at, declared_at, declared_by_key_id)"
            f" values (%s, %s, %s, %s, %s) returning {_COLUMNS}",
            (station_id, starts_at, ends_at, now, owner_key_id),
        )
        row = cur.fetchone()
        assert row is not None
        _revoke_in(conn, row, now)
    return row


def _revoke_in(conn: Connection, window: MaintenanceWindow, now: datetime) -> None:
    """``issued|held -> revoked`` for scheduled work overlapping ``window``.

    Only work not yet begun: a pass already under way is the station's, and is
    classified as whatever it turns out to be.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            with changed as (
                update assignments
                set state = 'revoked', revoked_reason = 'maintenance',
                    revoked_at = %(now)s
                where station_id = %(station)s
                  and decision = 'scheduled'
                  and state in ('issued', 'held')
                  and start_at > %(now)s
                  and start_at < %(ends)s and end_at > %(starts)s
                returning assignment_id, station_id, revoked_at
            )
            insert into assignment_revocations
                (assignment_id, station_id, event, reason, at)
            select assignment_id, station_id, 'revoked', 'maintenance', revoked_at
            from changed
            """,
            {
                "now": now,
                "station": window.station_id,
                "starts": window.starts_at,
                "ends": window.ends_at,
            },
        )


def withdraw_window(
    conn: Connection, *, station_id: str, window_id: int, now: datetime
) -> bool:
    """Withdraw one of the station's standing windows; ``False`` if none was."""
    with conn.cursor() as cur:
        cur.execute(
            "update maintenance_windows set withdrawn_at = greatest(%s, declared_at)"
            " where id = %s and station_id = %s and withdrawn_at is null",
            (now, window_id, station_id),
        )
        return cur.rowcount == 1
