"""Placing a received swath: pixel positions, the warp, and a whole fixture pass.

The last two tests are Stage 40's: *georeferencing a fixture pass agrees with
its known coastline to within the stated error*. The pass is flown on a
synthetic Meteor-like element set (sun-synchronous, about 820 km), scanned with
a nominal table of angles (not the instrument's), and its image is drawn from
the true ground under each pixel with an oblique coast. Placed with the right
line times, it agrees; placed with line times two seconds late, about 14 km
along the track, the coastline check says it is unverified.

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from meridian.orbit.scan_geometry import scan_ground_points
from meridian.orbit.types import ElementSet
from meridian_ingest.imagery.coastline import WARN_P95_KM, check_coastline
from meridian_ingest.imagery.model_geometry import Bounds
from meridian_ingest.imagery.swath import ControlGrid, pixel_positions, warp_swath

METEOR_LIKE = ElementSet(
    satellite_id="norad:57166",
    epoch=datetime(2026, 9, 21, tzinfo=UTC),
    line1="1 57166U 23091A   26264.00000000  .00000000  00000-0  00000-0 0  9990",
    line2="2 57166  98.7000 120.0000 0001000  90.0000 270.0000 14.20000000 10000",
)
START = datetime(2026, 9, 21, 0, 20, tzinfo=UTC)
LINE_S = 1.0 / 6.0
ROWS, COLS, EVERY = 481, 301, 16
ANGLES = np.linspace(-15.0, 15.0, COLS)


def _control(late_s: float = 0.0) -> ControlGrid:
    """The control grid a decoder's line times would give, ``late_s`` late."""
    rows = tuple(range(0, ROWS, EVERY))
    cols = tuple(range(0, COLS, 10))
    times = [START + timedelta(seconds=r * LINE_S + late_s) for r in rows]
    points = scan_ground_points(METEOR_LIKE, times, [float(ANGLES[c]) for c in cols])
    lat = np.array([[p.lat_deg if p else np.nan for p in row] for row in points])
    lon = np.array([[p.lon_deg if p else np.nan for p in row] for row in points])
    return ControlGrid(rows=rows, cols=cols, lat_deg=lat, lon_deg=lon)


def _coast(lat_c: float, lon_c: float) -> list[dict[str, object]]:
    """Land east of an oblique line through the pass's middle."""
    south, north = lat_c - 10.0, lat_c + 10.0
    return [
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [lon_c + (south - lat_c), south],
                    [lon_c + 30.0, south],
                    [lon_c + 30.0, north],
                    [lon_c + (north - lat_c), north],
                    [lon_c + (south - lat_c), south],
                ]
            ],
        }
    ]


def test_positions_are_the_control_points_where_they_were_computed() -> None:
    grid = _control()
    lat, lon, cut = pixel_positions(grid, (ROWS, COLS))
    assert lat.shape == (481, 301)
    assert cut == (slice(0, 481), slice(0, 301))
    for i, row in enumerate(grid.rows):
        for j, col in enumerate(grid.cols):
            assert lat[row, col] == pytest.approx(grid.lat_deg[i, j])
            assert lon[row, col] == pytest.approx(grid.lon_deg[i, j])


def test_between_control_points_the_scan_is_followed_to_well_under_a_pixel() -> None:
    grid = _control()
    lat, lon, _ = pixel_positions(grid, (ROWS, COLS))
    row, cols = 200, [5, 155, 295]
    exact = scan_ground_points(
        METEOR_LIKE,
        [START + timedelta(seconds=row * LINE_S)],
        [float(ANGLES[c]) for c in cols],
    )[0]
    for col, point in zip(cols, exact, strict=True):
        assert point is not None
        km = 111.32 * np.hypot(
            lat[row, col] - point.lat_deg,
            (lon[row, col] - point.lon_deg) * np.cos(np.radians(point.lat_deg)),
        )
        assert km < 0.2


def test_a_gap_in_the_control_grid_is_refused_not_bridged() -> None:
    grid = _control()
    lat = grid.lat_deg.copy()
    lat[3, :] = np.nan
    gapped = ControlGrid(
        rows=grid.rows, cols=grid.cols, lat_deg=lat, lon_deg=grid.lon_deg
    )
    with pytest.raises(ValueError, match="gap"):
        pixel_positions(gapped, (ROWS, COLS))
    with pytest.raises(ValueError, match="outside the image"):
        pixel_positions(grid, (ROWS - 1, COLS))


def test_the_warp_puts_a_feature_where_its_position_says() -> None:
    grid = _control()
    lat, lon, _ = pixel_positions(grid, (ROWS, COLS))
    channel = np.full((ROWS, COLS), 30, dtype=np.uint8)
    # Off-centre in both directions, so a flipped or swapped axis moves it.
    channel[98:103, 58:63] = 250
    placed = warp_swath(channel, lat, lon)

    bright = np.argwhere(placed.gray_alpha[0] > 140)
    assert len(bright) > 0
    row, col = bright.mean(axis=0)
    dx, _, west, _, e, north = placed.transform
    found_lat, found_lon = north + (row + 0.5) * e, west + (col + 0.5) * dx
    km = 111.32 * np.hypot(
        found_lat - lat[100, 60],
        (found_lon - lon[100, 60]) * np.cos(np.radians(lat[100, 60])),
    )
    assert km < 1.5 * placed.resolution_m / 1000.0


def test_the_warp_covers_the_swath_and_nothing_beyond_it() -> None:
    lat, lon, _ = pixel_positions(_control(), (ROWS, COLS))
    placed = warp_swath(np.full((ROWS, COLS), 90, dtype=np.uint8), lat, lon)
    alpha = placed.gray_alpha[1]
    height, width = alpha.shape
    assert alpha[height // 2, width // 2] == 255
    # The swath runs diagonally across its box, so two corners lie outside it.
    corners = [alpha[0, 0], alpha[0, -1], alpha[-1, 0], alpha[-1, -1]]
    assert corners.count(0) >= 2
    assert set(np.unique(alpha)) <= {0, 255}
    assert 900.0 < placed.resolution_m < 2000.0


def _fixture_pass() -> tuple[np.ndarray, list[dict[str, object]]]:
    """The image the sensor saw, drawn from the true ground, and its land."""
    lat, lon, _ = pixel_positions(_control(), (ROWS, COLS))
    land = _coast(float(lat[ROWS // 2, COLS // 2]), float(lon[ROWS // 2, COLS // 2]))
    lat_c, lon_c = float(lat[ROWS // 2, COLS // 2]), float(lon[ROWS // 2, COLS // 2])
    seen = lon > lon_c + (lat - lat_c)
    noise = np.random.default_rng(11).normal(0.0, 5.0, size=seen.shape)
    image = np.clip(np.where(seen, 170.0, 35.0) + noise, 0, 255).astype(np.uint8)
    return image, land


def test_a_fixture_pass_placed_from_its_orbit_agrees_with_its_coastline() -> None:
    image, land = _fixture_pass()
    lat, lon, cut = pixel_positions(_control(), (ROWS, COLS))
    check = check_coastline(image[cut], lat, lon, land)
    assert check.verdict == "consistent"
    assert check.p95_km is not None
    assert check.p95_km < 2.0


def test_the_same_pass_placed_with_late_line_times_is_unverified() -> None:
    image, land = _fixture_pass()
    lat, lon, cut = pixel_positions(_control(late_s=2.0), (ROWS, COLS))
    check = check_coastline(image[cut], lat, lon, land)
    assert check.verdict == "unverified"
    assert check.p95_km is not None
    assert check.p95_km > WARN_P95_KM


def test_a_swath_warped_onto_an_areas_box_fills_that_grid_and_says_how_much() -> None:
    lat, lon, _ = pixel_positions(_control(), (ROWS, COLS))
    lat_c, lon_c = float(lat[ROWS // 2, COLS // 2]), float(lon[ROWS // 2, COLS // 2])
    channel = np.full((ROWS, COLS), 90, dtype=np.uint8)

    inside = Bounds(lon_c - 0.5, lat_c - 0.5, lon_c + 0.5, lat_c + 0.5)
    placed = warp_swath(channel, lat, lon, box=inside)
    dx, _, west, _, e, north = placed.transform
    assert (west, north) == (inside.west, inside.north)
    assert dx == pytest.approx(-e / np.cos(np.radians(lat_c)), rel=1e-3)
    assert placed.covered_share == 1.0

    # A box across the swath's east edge: covered exactly where the swath's own
    # outline says, to within the warp's edge pixels. Nothing is drawn beyond it.
    row = ROWS // 3
    edge_lat, edge_lon = float(lat[row, -1]), float(lon[row, -1])
    straddling = Bounds(edge_lon - 1.0, edge_lat - 0.3, edge_lon + 1.0, edge_lat + 0.3)
    half = warp_swath(channel, lat, lon, box=straddling)
    inside = _inside_outline(half.transform, half.gray_alpha.shape[1:], lat, lon)
    covered = half.gray_alpha[1] == 255
    assert 0.2 < half.covered_share < 0.8
    assert np.mean(covered != inside) < 0.03

    away = Bounds(lon_c + 40.0, lat_c - 0.5, lon_c + 41.0, lat_c + 0.5)
    assert warp_swath(channel, lat, lon, box=away).covered_share == 0.0


def _inside_outline(
    transform: tuple[float, ...],
    shape: tuple[int, ...],
    lat: np.ndarray,
    lon: np.ndarray,
) -> np.ndarray:
    """Which picture pixels fall inside the swath's outline (even-odd rule)."""
    ring_lat = np.concatenate([lat[0], lat[1:, -1], lat[-1, ::-1], lat[::-1, 0]])
    ring_lon = np.concatenate([lon[0], lon[1:, -1], lon[-1, ::-1], lon[::-1, 0]])
    dx, _, west, _, e, north = transform
    rows, cols = np.mgrid[0 : shape[0], 0 : shape[1]]
    y, x = north + (rows + 0.5) * e, west + (cols + 0.5) * dx
    inside = np.zeros(shape, dtype=bool)
    x1, y1 = ring_lon, ring_lat
    x2, y2 = np.roll(ring_lon, -1), np.roll(ring_lat, -1)
    for ax, ay, bx, by in zip(x1, y1, x2, y2, strict=True):
        if ay == by:
            continue
        crosses = (ay > y) != (by > y)
        at = ax + (y - ay) * (bx - ax) / (by - ay)
        inside ^= crosses & (x < at)
    return inside


_Y, _X = np.indices((48, 48))
_LAT, _LON = (23.5 - _Y) * 0.01, (_X - 23.5) * 0.01
"""A plain 0.01° grid whose pixel centres are known exactly (Codex, S-7)."""


@pytest.mark.parametrize("axis", ["x", "y"])
def test_a_pixels_position_is_its_centre_not_its_corner(axis: str) -> None:
    channel = (4 * (_X if axis == "x" else _Y)).astype(np.uint8)
    placed = warp_swath(channel, _LAT, _LON, box=Bounds(-0.24, -0.24, 0.24, 0.24))
    dx, _, west, _, e, north = placed.transform
    at = (west + dx * 20.5) if axis == "x" else -(north + e * 20.5)
    expected = 4 * (at / 0.01 + 23.5)
    assert float(placed.gray_alpha[0, 20, 20]) == pytest.approx(expected, abs=0.6)


def test_a_box_half_covered_is_counted_half_covered() -> None:
    placed = warp_swath(
        _X.astype(np.uint8), _LAT, _LON, box=Bounds(-0.48, -0.2, 0, 0.2)
    )
    assert placed.covered_share == pytest.approx(0.5, abs=0.01)


def test_a_picture_too_large_is_refused_before_it_is_drawn() -> None:
    with pytest.raises(ValueError, match="pixels a side"):
        warp_swath(_X.astype(np.uint8), _LAT, _LON, box=Bounds(-60, -0.2, 60, 0.2))
