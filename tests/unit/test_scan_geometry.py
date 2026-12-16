"""A scanner's ground points, checked against what Skyfield says about them.

The authority is not this module: it is Skyfield's sub-satellite point and its
look angles, already tested against published examples. At nadir the ground
point must be the sub-satellite point. Off nadir, a site placed at the ground
point must see the satellite, at a range that puts it the scan angle away from
straight down, so the angle is recovered from Skyfield's own range by the law of
cosines rather than from this module's arithmetic.

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta, timezone

import pytest

from meridian.orbit.scan_geometry import GroundPoint, scan_ground_points
from meridian.orbit.skyfield_service import SkyfieldOrbitService
from meridian.orbit.types import ElementSet, GroundSite

LINE1 = "1 25544U 98067A   14020.93268519  .00009878  00000-0  18200-3 0  5082"
LINE2 = "2 25544  51.6498 109.4756 0003572  55.9686 274.8005 15.49815350868473"
T0 = datetime(2014, 1, 21, 22, 23, 4, tzinfo=UTC)
TIMES = [T0 + timedelta(minutes=minute) for minute in (0, 7, 19)]
ANGLES = [-50.0, -20.0, 0.0, 20.0, 50.0]
A_KM = 6378.137
B_KM = A_KM * (1.0 - 1.0 / 298.257223563)


@pytest.fixture(scope="module")
def service() -> SkyfieldOrbitService:
    return SkyfieldOrbitService()


@pytest.fixture
def iss() -> ElementSet:
    return ElementSet(satellite_id="norad:25544", epoch=T0, line1=LINE1, line2=LINE2)


def _point(row: list[GroundPoint | None], angle: float) -> GroundPoint:
    found = row[ANGLES.index(angle)]
    assert found is not None
    return found


def _radius_km(lat_deg: float) -> float:
    """Distance from Earth's centre to the WGS84 surface at a geodetic latitude."""
    phi = math.radians(lat_deg)
    num = (A_KM**2 * math.cos(phi)) ** 2 + (B_KM**2 * math.sin(phi)) ** 2
    den = (A_KM * math.cos(phi)) ** 2 + (B_KM * math.sin(phi)) ** 2
    return math.sqrt(num / den)


def _seen(
    service: SkyfieldOrbitService, iss: ElementSet, point: GroundPoint
) -> tuple[float, float]:
    """Elevation and range of the satellite from a site at ``point``."""
    site = GroundSite(lat_deg=point.lat_deg, lon_deg=point.lon_deg, alt_m=0.0)
    angle = service.look_angles(
        iss, site, point.t, point.t + timedelta(seconds=1), step_s=1.0
    )[0]
    return angle.elevation_deg, angle.range_km


def test_nadir_is_the_sub_satellite_point(
    service: SkyfieldOrbitService, iss: ElementSet
) -> None:
    rows = scan_ground_points(iss, TIMES, ANGLES)
    for moment, row in zip(TIMES, rows, strict=True):
        below = service.ground_track(
            iss, moment, moment + timedelta(seconds=1), step_s=1.0
        )[0]
        nadir = _point(row, 0.0)
        assert nadir.t == moment
        assert nadir.lat_deg == pytest.approx(below.lat_deg, abs=1e-6)
        assert nadir.lon_deg == pytest.approx(below.lon_deg, abs=1e-6)


@pytest.mark.parametrize("angle", [-50.0, -20.0, 20.0, 50.0])
def test_a_site_at_the_ground_point_sees_the_satellite_at_the_scan_angle(
    service: SkyfieldOrbitService, iss: ElementSet, angle: float
) -> None:
    rows = scan_ground_points(iss, TIMES, ANGLES)
    for row in rows:
        nadir, point = _point(row, 0.0), _point(row, angle)
        overhead, height_km = _seen(service, iss, nadir)
        elevation, range_km = _seen(service, iss, point)
        # From straight below, the range is the height: the satellite's distance
        # from Earth's centre is that plus the radius there, to well under 10 m.
        r = _radius_km(nadir.lat_deg) + height_km
        r_site = _radius_km(point.lat_deg)
        cos_off = (r * r + range_km**2 - r_site**2) / (2 * r * range_km)

        assert overhead == pytest.approx(90.0, abs=0.05)
        assert elevation > 0.0
        # Geocentric and geodetic down differ by at most ~0.19°.
        assert math.degrees(math.acos(cos_off)) == pytest.approx(abs(angle), abs=0.25)


def test_a_positive_angle_looks_right_of_the_direction_of_flight(
    iss: ElementSet,
) -> None:
    soon = [moment + timedelta(seconds=10) for moment in TIMES]
    now_rows = scan_ground_points(iss, TIMES, ANGLES)
    later_rows = scan_ground_points(iss, soon, ANGLES)
    for now, later in zip(now_rows, later_rows, strict=True):
        nadir, ahead = _point(now, 0.0), _point(later, 0.0)
        cos_lat = math.cos(math.radians(nadir.lat_deg))
        east = (ahead.lon_deg - nadir.lon_deg) * cos_lat
        track = (east, ahead.lat_deg - nadir.lat_deg)
        for angle, side in ((20.0, -1.0), (-20.0, 1.0)):
            looked = _point(now, angle)
            offset = (
                (looked.lon_deg - nadir.lon_deg) * cos_lat,
                looked.lat_deg - nadir.lat_deg,
            )
            # The cross product of track then offset is negative to the right.
            cross = track[0] * offset[1] - track[1] * offset[0]
            assert math.copysign(1.0, cross) == side


def test_a_look_past_the_horizon_finds_no_ground(iss: ElementSet) -> None:
    rows = scan_ground_points(iss, TIMES[:1], [0.0, 85.0, -85.0])
    assert rows[0][0] is not None
    assert rows[0][1:] == [None, None]


def test_a_line_time_must_be_utc(iss: ElementSet) -> None:
    local = T0.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
    with pytest.raises(ValueError, match="line_times"):
        scan_ground_points(iss, [local], ANGLES)
