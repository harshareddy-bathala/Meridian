"""An owner's diagnosed losses, in full (D-383).

The public list widens each window to whole minutes and publishes only the
findings it names, rounded (D-093, D-331), because a diagnosis holds a station's
exact angles, raw noise floor and blocked sectors. Those are the owner's own
station's, and they are what an owner needs to fix it, so this list gives them
as stored.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from meridian.api.dependencies import get_connection
from meridian.api.models.owner import OwnerLoss
from meridian.api.owner.errors import NO_STORE
from meridian.api.owner.sessions import OWNER_PREFIX, current_session
from meridian.api.public.reliability import deployed_reliability_config
from meridian.reliability.config import ReliabilityConfig
from meridian.reliability.diagnosis import METHOD
from meridian.store.loss_reads import find_losses
from meridian.store.owner_sessions import OwnerSession
from meridian.store.stations import Connection

__all__ = ["LOSSES_LISTED", "router"]

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)

LOSSES_LISTED = 100
"""The most recent hundred: more than a month for a station that loses a few a day."""


@router.get("/station/losses")
def own_losses(
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
    config: ReliabilityConfig = Depends(deployed_reliability_config),
) -> list[OwnerLoss]:
    """The station's diagnosed losses, the most recently diagnosed first."""
    rows = find_losses(
        conn,
        method=METHOD,
        config_sha256=config.diagnosis.sha256(),
        station_id=session.station_id,
        before_diagnosis_id=None,
        limit=LOSSES_LISTED,
    )
    response.headers.update(NO_STORE)
    return [
        OwnerLoss(
            diagnosis_id=row.diagnosis_id,
            assignment_id=row.assignment_id,
            satellite_id=row.satellite_id,
            window_start=row.window_start,
            window_end=row.window_end,
            classification=row.classification,
            cause=row.cause,
            tested=list(row.candidates_json),
            method=row.method,
            computed_at=row.computed_at,
            simulated=row.simulated,
        )
        for row in rows
    ]
