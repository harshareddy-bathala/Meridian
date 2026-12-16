"""Where a cross-track scanner's pixels fall on the ground, from the orbit flown.

An imager such as Meteor-M's MSU-MR sweeps one line across the track at a time.
Given the pass's element set, the instant a line was scanned and the scan angle
of a pixel in it, this finds the point on the WGS84 ellipsoid that pixel saw.
Those points are the control points a received image is placed with (D-394).

**What is modelled, and what is not.** The look direction is the ellipsoid
normal beneath the satellite (nominal nadir), turned about the along-track axis
by the scan angle. The along-track axis is the inertial velocity, made
perpendicular to nadir. A positive angle looks to the right of the direction of
flight. Roll, pitch and yaw errors, and any timing offset in the instrument, are
not modelled here: this is the nominal geometry, and how far the truth sits from
it is measured afterwards against coastlines, never assumed (D-394).

**Whose arithmetic.** Skyfield propagates the element set with SGP4, rotates
GCRS into the Earth-fixed ITRS, finds the point beneath the satellite and turns
an Earth-fixed point back into latitude and longitude (rule 1). Ours are only
the look direction and where that ray meets the ellipsoid, which is a quadratic.

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np
from numpy.typing import NDArray
from skyfield.api import EarthSatellite, load, wgs84
from skyfield.framelib import itrs
from skyfield.timelib import Time
from skyfield.toposlib import ITRSPosition
from skyfield.units import Distance

from meridian.orbit.types import ElementSet, require_utc

__all__ = ["GroundPoint", "scan_ground_points"]

_EQUATORIAL_KM = float(wgs84.radius.km)
_POLAR_KM = _EQUATORIAL_KM * (1.0 - 1.0 / float(wgs84.inverse_flattening))
# Bundled leap seconds, as the service's: placing works with the network down.
_TIMESCALE = load.timescale(builtin=True)

Vector = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class GroundPoint:
    """The ground one pixel saw: when, at what scan angle, and where."""

    t: datetime
    scan_angle_deg: float
    lat_deg: float
    lon_deg: float


def scan_ground_points(
    element_set: ElementSet,
    line_times: Sequence[datetime],
    scan_angles_deg: Sequence[float],
) -> list[list[GroundPoint | None]]:
    """The ground point of each scan angle, for each line's instant.

    Args:
        element_set: The set the pass was flown on, ideally the decoder's own.
        line_times: When each line was scanned, UTC. Taken from the decoder,
            never inferred here (S-2).
        scan_angles_deg: Each pixel's angle from nadir, positive to the right
            of the direction of flight.

    Returns:
        One row per line time, one entry per scan angle. ``None`` where the
        look direction misses the Earth.

    Raises:
        ValueError: A line time is not UTC.
    """
    satellite = EarthSatellite(
        element_set.line1, element_set.line2, element_set.satellite_id, _TIMESCALE
    )
    angles = np.radians(np.asarray(scan_angles_deg, dtype=np.float64))
    rows = []
    for index, moment in enumerate(line_times):
        t = _TIMESCALE.from_datetime(require_utc(moment, f"line_times[{index}]"))
        rows.append(_line(satellite, t, moment, angles, scan_angles_deg))
    return rows


def _line(
    satellite: EarthSatellite,
    t: Time,
    moment: datetime,
    angles: Vector,
    angles_deg: Sequence[float],
) -> list[GroundPoint | None]:
    """One scan line's ground points."""
    geocentric = satellite.at(t)
    rotation = np.asarray(itrs.rotation_at(t), dtype=np.float64)
    origin = rotation @ np.asarray(geocentric.position.km, dtype=np.float64)
    heading = rotation @ np.asarray(geocentric.velocity.km_per_s, dtype=np.float64)

    below = wgs84.subpoint_of(geocentric)
    lat, lon = float(below.latitude.radians), float(below.longitude.radians)
    nadir = -np.array(
        [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]
    )
    along = heading - np.dot(heading, nadir) * nadir
    along /= np.linalg.norm(along)
    right = np.cross(nadir, along)

    looks = np.outer(np.cos(angles), nadir) + np.outer(np.sin(angles), right)
    reach = _first_hit_km(origin, looks)
    hits = np.isfinite(reach)
    points: list[GroundPoint | None] = [None] * len(angles)
    if not hits.any():
        return points
    ground = origin[:, None] + looks[hits].T * reach[hits]
    where = wgs84.latlon_of(ITRSPosition(Distance(km=ground)).at(t))
    lats = np.atleast_1d(where[0].degrees)
    lons = np.atleast_1d(where[1].degrees)
    for slot, column in enumerate(np.flatnonzero(hits)):
        points[column] = GroundPoint(
            t=moment,
            scan_angle_deg=float(angles_deg[int(column)]),
            lat_deg=float(lats[slot]),
            lon_deg=float(lons[slot]),
        )
    return points


def _first_hit_km(origin: Vector, looks: Vector) -> Vector:
    """How far along each unit look direction the ray first meets the ellipsoid.

    Scaling the axes by the ellipsoid's radii turns it into the unit sphere, so
    the ray ``origin + s * look`` meets it where ``|o' + s l'|^2 = 1``. The
    nearer root is the ground the pixel sees; no real root means a miss (inf).
    """
    radii = np.array([_EQUATORIAL_KM, _EQUATORIAL_KM, _POLAR_KM])
    o = origin / radii
    d = looks / radii
    a = np.einsum("ij,ij->i", d, d)
    b = 2.0 * (d @ o)
    c = float(o @ o) - 1.0
    discriminant = b * b - 4.0 * a * c
    reach = np.full(len(looks), np.inf)
    seen = discriminant >= 0.0
    near = (-b[seen] - np.sqrt(discriminant[seen])) / (2.0 * a[seen])
    reach[seen] = np.where(near > 0.0, near, np.inf)
    return reach
