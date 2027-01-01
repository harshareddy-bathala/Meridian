"""What the live stream compares, read from the store.

Every mark is a fingerprint of facts a public endpoint already states, at the
precision it states them. **A mark about a pass moves on a whole minute only:**
a decode, a loss, a round of the scheduler or a pass beginning is counted from
the minute after it was written, so the moment a stream speaks says nothing
about when a station heard its satellite (D-093, D-410).

Reference: docs/DECISIONS.md D-054, D-093, D-410.
"""

from __future__ import annotations

from datetime import datetime

from meridian.api.live_feed import Marks, fingerprint
from meridian.api.public.window_privacy import floor_minute
from meridian.registry.liveness import derive_liveness
from meridian.reliability.config import ReliabilityConfig
from meridian.reliability.diagnosis import METHOD as DIAGNOSIS_METHOD
from meridian.reliability.watch_run import watched_under
from meridian.store.live_reads import (
    MinuteMarks,
    find_minute_marks,
    find_prompt_marks,
    find_station_marks,
)
from meridian.store.stations import Connection

__all__ = ["MarksReader"]


class MarksReader:
    """Reads the marks, asking about passes once a minute.

    One for each worker, kept between reads.
    """

    def __init__(self) -> None:
        """Hold nothing; the first read asks for everything."""
        self._held: tuple[datetime, MinuteMarks] | None = None

    def read(
        self, conn: Connection, *, now: datetime, config: ReliabilityConfig
    ) -> Marks:
        """The marks at ``now``.

        Args:
            conn: An open connection. Read-only.
            now: The platform's clock, timezone-aware UTC.
            config: The deployment's reliability configuration, which names the
                diagnoses and warnings read.
        """
        passes = self._at_minute(conn, floor_minute(now), config)
        watch = watched_under(config)
        prompt = find_prompt_marks(
            conn, watched_under=(watch.watch_method, watch.watch_sha256)
        )
        stations = find_station_marks(conn)
        newest_station = max((one.registered_at for one in stations), default=None)
        outcomes = (passes.decoded_at, passes.diagnosed_at)
        return Marks(
            stations=fingerprint(
                *(
                    (
                        one.station_id,
                        one.name,
                        derive_liveness(one.last_heartbeat_at, now=now),
                    )
                    for one in stations
                )
            ),
            passes=fingerprint(
                passes.classified_at,
                passes.decided_at,
                passes.revoked_at,
                *outcomes,
                *passes.under_way,
            ),
            events=fingerprint(newest_station, prompt.warning_at, *outcomes),
            warnings=fingerprint(prompt.warning_at),
            conditions=fingerprint(prompt.sample_id),
            tracks=fingerprint(prompt.element_set_id),
        )

    def _at_minute(
        self, conn: Connection, minute: datetime, config: ReliabilityConfig
    ) -> MinuteMarks:
        held = self._held
        if held is None or held[0] != minute:
            under = (DIAGNOSIS_METHOD, config.diagnosis.sha256())
            read = find_minute_marks(conn, minute=minute, diagnosed_under=under)
            held = self._held = (minute, read)
        return held[1]
