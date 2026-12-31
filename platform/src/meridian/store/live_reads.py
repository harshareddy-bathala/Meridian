"""The newest of each thing the live page draws, to tell when one has changed.

Two reads, not one, because they are asked at different rates. The first is
cheap enough for every few seconds. The second is about passes, whose times are
published to the whole minute (D-093), so a minute's answer is read once and
nothing newer than that minute is in it (D-410).

Neither returns anything a reader is shown. A caller compares two answers and
says which public view to read again.

Reference: docs/DECISIONS.md D-093, D-292, D-363, D-410.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from psycopg.rows import class_row

from meridian.store.stations import Connection

__all__ = [
    "MinuteMarks",
    "PromptMarks",
    "StationMark",
    "find_minute_marks",
    "find_prompt_marks",
    "find_station_marks",
]

_MINUTE = timedelta(minutes=1)

_REPORT_LAG = timedelta(days=30)
"""MSP's oldest acceptable observation (D-013), as ``event_reads`` bounds its
own read: the hypertable is partitioned on ``started_at``."""


@dataclass(frozen=True, slots=True)
class StationMark:
    """What the directory shows of one station that can change."""

    station_id: str
    name: str
    registered_at: datetime
    last_heartbeat_at: datetime | None


@dataclass(frozen=True, slots=True)
class PromptMarks:
    """The newest record of each kind that is published as it happens."""

    warning_at: datetime | None
    """When a receive-chain warning was last raised or cleared."""

    sample_id: int | None
    """The newest published condition held, Kp or cloud cover."""

    element_set_id: int | None


@dataclass(frozen=True, slots=True)
class MinuteMarks:
    """What there was to say about passes when one minute began."""

    decoded_at: datetime | None
    diagnosed_at: datetime | None
    classified_at: datetime | None
    decided_at: datetime | None
    revoked_at: datetime | None
    """When work was last revoked or given back."""

    under_way: list[str]
    """Every scheduled assignment whose published window holds the minute."""


def find_station_marks(conn: Connection) -> list[StationMark]:
    """Every station in the directory, by id. Soft-deleted ones are left out."""
    with conn.cursor(row_factory=class_row(StationMark)) as cur:
        cur.execute(
            """
            select station_id, name, registered_at, last_heartbeat_at
            from stations
            where deleted_at is null
            order by station_id
            """
        )
        return cur.fetchall()


def find_prompt_marks(
    conn: Connection, *, watched_under: tuple[str, bytes]
) -> PromptMarks:
    """The newest warning, condition and element set.

    Args:
        conn: An open connection. Read-only.
        watched_under: The deployment's watch method and hash (D-292).
    """
    method, sha256 = watched_under
    with conn.cursor(row_factory=class_row(PromptMarks)) as cur:
        cur.execute(
            """
            select
                (select max(greatest(w.raised_at, w.cleared_at))
                 from receive_chain_warnings w
                 where w.method = %(method)s and w.config_sha256 = %(sha256)s
                ) as warning_at,
                (select max(e.sample_id) from environment_samples e) as sample_id,
                (select max(s.id) from element_sets s) as element_set_id
            """,
            {"method": method, "sha256": sha256},
        )
        return cur.fetchall()[0]


def find_minute_marks(
    conn: Connection, *, minute: datetime, diagnosed_under: tuple[str, bytes]
) -> MinuteMarks:
    """What there was to say about passes when ``minute`` began.

    Args:
        conn: An open connection. Read-only.
        minute: A whole minute, timezone-aware UTC. No record written at or
            after it is counted.
        diagnosed_under: The deployment's diagnosis method and hash (D-272).

    Returns:
        The newest of each record written before the minute, and the scheduled
        assignments under way in it. A window is published widened to whole
        minutes, so one that starts later in this minute is already under way
        in what a reader sees.
    """
    method, sha256 = diagnosed_under
    with conn.cursor(row_factory=class_row(MinuteMarks)) as cur:
        cur.execute(
            """
            select
                (select max(o.submitted_at) from observations o
                 where o.outcome = 'decoded'
                   and o.started_at >= %(minute)s - %(lag)s
                   and o.submitted_at < %(minute)s
                ) as decoded_at,
                (select max(d.computed_at) from loss_diagnoses d
                 where d.method = %(method)s and d.config_sha256 = %(sha256)s
                   and d.computed_at < %(minute)s
                ) as diagnosed_at,
                (select max(c.classified_at) from pass_classifications c
                 where c.classified_at < %(minute)s
                ) as classified_at,
                (select max(r.decided_at) from schedule_runs r
                 where r.decided_at < %(minute)s
                ) as decided_at,
                (select max(v.at) from assignment_revocations v
                 where v.at < %(minute)s
                ) as revoked_at,
                array(select a.assignment_id from assignments a
                      where a.decision = 'scheduled'
                        and a.state <> 'revoked'
                        and a.start_at < %(next)s
                        and a.end_at > %(minute)s
                      order by a.assignment_id
                ) as under_way
            """,
            {
                "minute": minute,
                "next": minute + _MINUTE,
                "lag": _REPORT_LAG,
                "method": method,
                "sha256": sha256,
            },
        )
        return cur.fetchall()[0]
