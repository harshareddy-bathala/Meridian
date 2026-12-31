"""Where on Earth the Sun is overhead, for drawing the edge of night.

The Astronomical Almanac's low-precision formulas for the Sun (section C, "Low
precision formulas for the Sun"), stated there as good to 0.01° between 1950
and 2050, with Greenwich mean sidereal time from the same source. Skyfield
would answer to a fraction of an arcsecond, from a 17 MB planetary ephemeris
that has to be downloaded. A line on a world map needs neither.

**For display only.** No schedule, prediction or reception verdict may read it.

Reference: docs/DECISIONS.md D-411.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from meridian.orbit.types import require_utc

__all__ = ["SubsolarPoint", "subsolar_point"]

_J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
_DAY_S = 86_400.0


@dataclass(frozen=True, slots=True)
class SubsolarPoint:
    """The point on the ground where the Sun stands overhead."""

    lat_deg: float
    lon_deg: float
    """ISO 6709, −180 to +180."""


def subsolar_point(at: datetime) -> SubsolarPoint:
    """The subsolar point at ``at``, to about a hundredth of a degree.

    UTC stands in for UT1, which it follows to within 0.9 s: 0.004° of
    longitude.

    Raises:
        ValueError: ``at`` is not UTC.
    """
    days = (require_utc(at, "at") - _J2000).total_seconds() / _DAY_S
    mean_longitude = 280.460 + 0.9856474 * days
    anomaly = math.radians(357.528 + 0.9856003 * days)
    ecliptic_longitude = math.radians(
        mean_longitude + 1.915 * math.sin(anomaly) + 0.020 * math.sin(2 * anomaly)
    )
    obliquity = math.radians(23.439 - 0.0000004 * days)

    right_ascension = math.degrees(
        math.atan2(
            math.cos(obliquity) * math.sin(ecliptic_longitude),
            math.cos(ecliptic_longitude),
        )
    )
    declination = math.asin(math.sin(obliquity) * math.sin(ecliptic_longitude))
    sidereal = 280.46061837 + 360.98564736629 * days
    return SubsolarPoint(
        lat_deg=math.degrees(declination),
        lon_deg=(right_ascension - sidereal + 180.0) % 360.0 - 180.0,
    )
