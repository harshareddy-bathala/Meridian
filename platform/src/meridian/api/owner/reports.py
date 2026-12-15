"""The reports written for an owner's station, in the words they were sent (D-383).

A report is stored as what it was written from, and its words are rendered
again from those rows by its own template version, as the sender renders it,
so the page shows what was sent and nothing has to keep a copy of the text.
Reports exist only for stations the team operates (D-107 option b); for any
other station this list is empty.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from meridian.api.dependencies import get_connection
from meridian.api.models.owner import OwnerReport
from meridian.api.owner.errors import NO_STORE
from meridian.api.owner.sessions import OWNER_PREFIX, current_session
from meridian.notifications.send import regenerate
from meridian.store.owner_sessions import OwnerSession
from meridian.store.report_deliveries import StoredDelivery, find_deliveries
from meridian.store.stations import Connection

__all__ = ["REPORTS_LISTED", "router"]

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)

REPORTS_LISTED = 50
"""About a week of pass reports and the weekly summaries beside them."""


def _report(conn: Connection, stored: StoredDelivery) -> OwnerReport:
    try:
        rendered = regenerate(conn, stored).rendered
    except (LookupError, KeyError, TypeError, ValueError):
        # A row it names is gone, or a template retired: the report is listed,
        # and says so, rather than taking the page down with it.
        subject, body = None, None
    else:
        subject, body = rendered.subject, rendered.body
    return OwnerReport(
        id=stored.id,
        kind=stored.kind,
        queued_at=stored.queued_at,
        state=stored.state,
        simulated=stored.simulated,
        subject=subject,
        body=body,
    )


@router.get("/station/reports")
def own_reports(
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[OwnerReport]:
    """The station's most recent reports, newest first, with their words."""
    stored = find_deliveries(conn, station_id=session.station_id, limit=REPORTS_LISTED)
    response.headers.update(NO_STORE)
    return [_report(conn, one) for one in stored]
