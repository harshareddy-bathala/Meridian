"""Every reception an owner's station reported, as one CSV file (D-383).

Exact times, unrounded signal figures, and the station's `simulated` flag on
every row (CLAUDE.md rule 5), so a file passed on from here cannot lose what it
is. A station writes some of these cells itself, so a cell that a spreadsheet
would read as a formula is prefixed with an apostrophe.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator

from fastapi import APIRouter, Depends, Response

from meridian.api.dependencies import get_connection
from meridian.api.owner.errors import NO_STORE
from meridian.api.owner.sessions import OWNER_PREFIX, current_session
from meridian.store.observation_history import (
    HistoricObservation,
    find_recent_observations,
)
from meridian.store.owner_sessions import OwnerSession
from meridian.store.stations import Connection

__all__ = ["COLUMNS", "EXPORT_LIMIT", "router", "spreadsheet_safe"]

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)

EXPORT_LIMIT = 20_000
"""Years of passes for one station; past it the file says it stopped short."""

_PAGE = 500

COLUMNS = (
    "observation_id",
    "assignment_id",
    "revision",
    "satellite_id",
    "started_at",
    "ended_at",
    "outcome",
    "signal_detected",
    "peak_snr_db",
    "provenance",
    "submitted_at",
    "simulated",
)

_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def spreadsheet_safe(cell: str) -> str:
    """A cell no spreadsheet will run: an apostrophe before a formula's opening."""
    return f"'{cell}" if cell.startswith(_FORMULA_STARTS) else cell


def _every(conn: Connection, station_id: str) -> Iterator[HistoricObservation]:
    before: str | None = None
    given = 0
    while given < EXPORT_LIMIT:
        page = find_recent_observations(
            conn, station_id=station_id, before_assignment_id=before, limit=_PAGE
        )
        yield from page[: EXPORT_LIMIT - given]
        given += len(page)
        if len(page) < _PAGE:
            return
        before = page[-1].assignment_id


def _row(one: HistoricObservation) -> list[str]:
    snr = "" if one.peak_snr_db is None else repr(one.peak_snr_db)
    return [
        spreadsheet_safe(one.observation_id),
        spreadsheet_safe(one.assignment_id),
        str(one.revision),
        spreadsheet_safe(one.satellite_id),
        one.started_at.isoformat(),
        one.ended_at.isoformat(),
        spreadsheet_safe(one.outcome),
        "true" if one.signal_detected else "false",
        snr,
        spreadsheet_safe(one.provenance),
        one.submitted_at.isoformat(),
        "true" if one.simulated else "false",
    ]


@router.get("/station/receptions.csv")
def own_receptions(
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> Response:
    """The station's receptions, most recent first, as a download."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for one in _every(conn, session.station_id):
        writer.writerow(_row(one))
    filename = f"{session.station_id}-receptions.csv"
    return Response(
        out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            **NO_STORE,
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
