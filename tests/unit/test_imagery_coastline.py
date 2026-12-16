"""The coastline check, on images whose true placement error is known.

Each image is drawn analytically: land wherever the true ground lies east of a
straight, oblique coast, and the check is handed a placement off by a chosen
distance. So the offset it should find is arithmetic in this file, not a
property of the code under test. A shift east of ``d`` km moves the coast by
``d`` times the eastward share of the coast's normal.

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from meridian_ingest.imagery.coastline import (
    MIN_MATCHES,
    WARN_P95_KM,
    _profile_matches,
    check_coastline,
)

ROWS, COLS, STEP = 400, 300, 0.01
SOUTH, WEST = 15.0, 73.0
KM_PER_DEG_LAT = 111.2


def _coast_lon(lat: Any) -> Any:
    """The coast: land is east of this longitude, which drifts east going north."""
    return 74.0 + 0.5 * (lat - SOUTH)


def _grid() -> tuple[np.ndarray, np.ndarray]:
    rows, cols = np.mgrid[0:ROWS, 0:COLS]
    lat = SOUTH + (ROWS - 1 - rows) * STEP
    lon = WEST + cols * STEP
    return lat.astype(np.float64), lon.astype(np.float64)


LAND = [
    {
        "type": "Polygon",
        "coordinates": [
            [
                [_coast_lon(SOUTH - 1), SOUTH - 1],
                [80.0, SOUTH - 1],
                [80.0, SOUTH + 6],
                [_coast_lon(SOUTH + 6), SOUTH + 6],
                [_coast_lon(SOUTH - 1), SOUTH - 1],
            ]
        ],
    }
]


def _image(shift_east_km: float, *, clouds: bool = False) -> np.ndarray:
    """What the sensor saw, when the placement is ``shift_east_km`` off."""
    lat, lon = _grid()
    true_lon = lon + shift_east_km / (KM_PER_DEG_LAT * np.cos(np.radians(lat)))
    land = true_lon > _coast_lon(lat)
    noise = np.random.default_rng(7).normal(0.0, 6.0, size=land.shape)
    image = np.where(land, 180.0, 40.0) + noise
    if clouds:
        # Bright cloud over the sea, a few pixels short of the coast.
        image[150:190, 195:212] = 230.0
    return image


def _across_share() -> float:
    """The eastward share of the coast's unit normal, in kilometres."""
    east = 1.0 / math.cos(math.radians(SOUTH + 2.0))
    north = -0.5
    return east / math.hypot(east, north)


def test_a_true_placement_agrees_to_within_a_pixel() -> None:
    lat, lon = _grid()
    check = check_coastline(_image(0.0), lat, lon, LAND)
    assert check.verdict == "consistent"
    assert check.matched >= MIN_MATCHES
    assert check.bins_covered >= 3
    assert check.p95_km is not None
    assert check.p95_km < 1.5


@pytest.mark.parametrize("shift_km", [4.0, 7.0])
def test_a_placement_inside_the_threshold_is_consistent(shift_km: float) -> None:
    lat, lon = _grid()
    check = check_coastline(_image(shift_km), lat, lon, LAND)
    expected = shift_km * _across_share()
    assert check.verdict == "consistent"
    assert check.median_km == pytest.approx(expected, abs=1.5)


@pytest.mark.parametrize("shift_km", [14.0, 20.0])
def test_a_placement_beyond_the_threshold_is_unverified(shift_km: float) -> None:
    lat, lon = _grid()
    check = check_coastline(_image(shift_km), lat, lon, LAND)
    assert check.verdict == "unverified"
    assert check.p95_km is not None
    assert check.p95_km > WARN_P95_KM
    assert check.median_km == pytest.approx(shift_km * _across_share(), abs=1.5)
    assert "over 10 km" in check.reason


def test_cloud_over_the_sea_is_left_unmatched_not_measured() -> None:
    lat, lon = _grid()
    clear = check_coastline(_image(0.0), lat, lon, LAND)
    cloudy = check_coastline(_image(0.0, clouds=True), lat, lon, LAND)
    assert cloudy.unmatched > clear.unmatched
    assert cloudy.p95_km is not None
    assert cloudy.p95_km < 1.5


def test_an_image_with_no_coast_has_no_residual_and_says_so() -> None:
    lat, lon = _grid()
    sea = np.random.default_rng(3).normal(40.0, 6.0, size=(ROWS, COLS))
    check = check_coastline(sea, lat, lon, [])
    assert check.matched == 0
    assert check.p95_km is None
    assert check.verdict == "unverified"
    assert "no coastline" in check.reason


def test_a_handful_of_matches_cannot_vouch_for_a_placement() -> None:
    lat, lon = _grid()
    strip = (slice(0, 80), slice(None))
    check = check_coastline(_image(0.0)[strip], lat[strip], lon[strip], LAND)
    assert 0 < check.matched < MIN_MATCHES
    assert check.verdict == "unverified"
    assert check.reason.startswith("only ")


def test_mismatched_shapes_and_the_antimeridian_are_refused() -> None:
    lat, lon = _grid()
    with pytest.raises(ValueError, match="share one shape"):
        check_coastline(_image(0.0)[:-1], lat, lon, LAND)
    wrapped = lon.copy()
    wrapped[:, : COLS // 2] = 179.5
    wrapped[:, COLS // 2 :] = -179.5
    with pytest.raises(ValueError, match="antimeridian"):
        check_coastline(_image(0.0), lat, wrapped, LAND)


def test_the_reach_is_measured_on_the_ground_where_pixels_spread_apart() -> None:
    """Pixels far apart in one stretch do not widen the 30 km reach (Codex, S-7)."""
    index = np.arange(101)
    lon = index * 0.009 + np.clip(index - 70, 0, 30) * 0.02
    found, missed = _profile_matches(
        index > 70, index > 82, np.zeros_like(lon), lon, np.ones_like(lon)
    )
    assert (found, missed) == ([], 1)
