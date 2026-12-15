"""What an owner reads about their own station, in full (D-383).

Every route here reads the signed-in session's station and no other: the
station id comes from the session, never from the path or the query, so there
is no parameter an owner could change to read someone else's. Nothing here goes
through the public pages' rounding (D-082, D-093): an owner sees the position
they declared and the windows they were given, exactly.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from meridian.api import platform_clock
from meridian.api.dependencies import get_connection
from meridian.api.models.owner import OwnerAssignment, OwnerHeartbeat, OwnerStation
from meridian.api.owner.errors import NO_STORE, NOT_FOUND, OwnerError
from meridian.api.owner.sessions import OWNER_PREFIX, current_session
from meridian.store.assignment_log import find_assignments
from meridian.store.heartbeats import find_heartbeats_before
from meridian.store.owner_sessions import OwnerSession
from meridian.store.station_directory import find_station
from meridian.store.stations import Connection

__all__ = ["router"]

router = APIRouter(prefix=OWNER_PREFIX, tags=["owner"], include_in_schema=False)


@router.get("/station")
def own_station(
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> OwnerStation:
    """The station at full precision, and the client's latest heartbeat."""
    station = find_station(conn, session.station_id)
    if station is None:
        raise OwnerError(NOT_FOUND, "This key's station is no longer registered.")
    latest = find_heartbeats_before(conn, session.station_id, None, 1)
    response.headers.update(NO_STORE)
    return OwnerStation(
        station_id=station.station_id,
        name=station.name,
        operator=station.operator,
        lat_deg=station.lat_deg,
        lon_deg=station.lon_deg,
        alt_m=station.alt_m,
        location_precision_decimals=station.location_precision_decimals,
        simulated=station.simulated,
        registered_at=station.registered_at,
        last_heartbeat_at=station.last_heartbeat_at,
        latest_heartbeat=(
            OwnerHeartbeat(
                sent_at=latest[0].sent_at,
                received_at=latest[0].received_at,
                state=latest[0].state,
                held_assignments=list(latest[0].held_assignments),
                listening_assignment_id=latest[0].listening_assignment_id,
                listening_satellite_id=latest[0].listening_satellite_id,
                listening_freq_hz=latest[0].listening_freq_hz,
                listening_mode=latest[0].listening_mode,
                clock_offset_s=latest[0].clock_offset_s,
                clock_uncertainty_s=latest[0].clock_uncertainty_s,
            )
            if latest
            else None
        ),
    )


UPCOMING_LIMIT = 200
"""More than a week of passes for a station with one antenna."""


@router.get("/station/assignments")
def own_assignments(
    response: Response,
    session: OwnerSession = Depends(current_session),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[OwnerAssignment]:
    """Every decision whose window has not closed, soonest first, to the second.

    The public schedule widens each window to whole minutes (D-093); an owner
    planning around a pass needs the window the station was actually given.
    """
    decisions = find_assignments(
        conn,
        not_before=platform_clock.utc_now(),
        station_id=session.station_id,
        decision=None,
        after_assignment_id=None,
        limit=UPCOMING_LIMIT,
    )
    response.headers.update(NO_STORE)
    return [
        OwnerAssignment(
            assignment_id=one.assignment_id,
            satellite_id=one.satellite_id,
            start_at=one.start_at,
            end_at=one.end_at,
            centre_freq_hz=one.centre_freq_hz,
            mode=one.mode,
            timing_uncertainty_s=one.timing_uncertainty_s,
            predicted_yield=one.predicted_yield,
            decision=one.decision,
            reason=one.reason,
            state=one.state,
            simulated=one.simulated,
        )
        for one in decisions
    ]
