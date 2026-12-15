"""A received swath image, placed on the ground and drawn on a map's grid.

A station's image is not on any map grid: it is lines scanned across the track,
one after another. Placing it takes two steps (D-394):

1. **Each pixel's position**, from control points. The orbit service gives the
   ground under a sparse grid of rows and columns (``scan_ground_points``);
   between them, latitude and longitude are interpolated bilinearly. Nothing is
   extrapolated: the image is cut to its outermost control rows and columns. A
   control grid with a gap, a line time the decoder did not give, is refused
   rather than bridged, because a bridged gap is a guessed time (S-2).
2. **The warp**, by GDAL's geolocation-array transformer, which is built for
   exactly this: a raster whose every pixel has its own longitude and latitude.
   The result is a north-up EPSG:4326 picture whose pixels are square on the
   ground at its centre latitude, as every Stage 38 scene is (D-373), with an
   alpha band saying which pixels the swath covered.

The positions are also what the coastline check reads, in the swath's own rows
and columns, before any resampling (``coastline.check_coastline``).

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeAlias

import numpy as np
from numpy.typing import NDArray
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.warp import reproject

from meridian_ingest.imagery.model_checks import MAX_SIDE_PX
from meridian_ingest.imagery.model_geometry import Bounds

__all__ = ["ControlGrid", "PlacedSwath", "pixel_positions", "warp_swath"]

Grid = NDArray[np.float64]
Cut: TypeAlias = "tuple[slice[int, int, None], slice[int, int, None]]"
"""The rows and columns of an image that its positions cover."""

WGS84 = "EPSG:4326"
_KM_PER_DEG = 111.32
_EARTH_KM = 6371.0088
_OPAQUE = 255
_HALF_COVERED = 128
_MIN_SPAN = 2
_HALF_TURN_DEG = 180.0


@dataclass(frozen=True)
class ControlGrid:
    """Ground positions at a sparse grid of the image's rows and columns."""

    rows: tuple[int, ...]
    """Image rows with control points, increasing."""
    cols: tuple[int, ...]
    """Image columns with control points, increasing."""
    lat_deg: Grid
    """``len(rows)`` by ``len(cols)``; NaN where the look missed the Earth."""
    lon_deg: Grid


@dataclass(frozen=True)
class PlacedSwath:
    """A swath warped onto a north-up EPSG:4326 grid."""

    gray_alpha: NDArray[np.uint8]
    """Two bands: the channel, and 255 where the swath covered the pixel."""
    transform: tuple[float, float, float, float, float, float]
    """``(dx, 0, west, 0, -dy, north)`` in degrees."""
    resolution_m: float
    """The picture's pixel on the ground, north to south."""
    covered_share: float
    """The share of the box's area the swath covered, in ``[0, 1]``: from the
    warped coverage before it is cut to whole pixels, and with the grid's last
    row and column counted only for the part of them inside the box."""


def pixel_positions(
    grid: ControlGrid, shape: tuple[int, int]
) -> tuple[Grid, Grid, Cut]:
    """Every pixel's latitude and longitude, inside the control grid's span.

    Returns:
        Latitudes, longitudes, and the rows and columns of the image they
        cover: the image cut to its first and last control row and column.

    Raises:
        ValueError: The grid does not fit the image, has fewer than two rows or
            columns, has a missing point, or spans the antimeridian.
    """
    rows, cols = np.asarray(grid.rows), np.asarray(grid.cols)
    expected = (len(rows), len(cols))
    if grid.lat_deg.shape != expected or grid.lon_deg.shape != expected:
        raise ValueError("the control grid's arrays do not match its rows and cols")
    if len(rows) < _MIN_SPAN or len(cols) < _MIN_SPAN:
        raise ValueError("a control grid needs at least two rows and two columns")
    if np.any(np.diff(rows) <= 0) or np.any(np.diff(cols) <= 0):
        raise ValueError("control rows and columns must increase")
    if rows[0] < 0 or cols[0] < 0 or rows[-1] >= shape[0] or cols[-1] >= shape[1]:
        raise ValueError("the control grid reaches outside the image")
    if not (np.isfinite(grid.lat_deg).all() and np.isfinite(grid.lon_deg).all()):
        raise ValueError("the control grid has a gap; a gap is not interpolated")
    if np.ptp(grid.lon_deg) > _HALF_TURN_DEG:
        raise ValueError("a swath spanning the antimeridian is not handled")
    want_rows = np.arange(rows[0], rows[-1] + 1)
    want_cols = np.arange(cols[0], cols[-1] + 1)
    lat = _bilinear(grid.lat_deg, rows, cols, want_rows, want_cols)
    lon = _bilinear(grid.lon_deg, rows, cols, want_rows, want_cols)
    cut = (
        slice(int(rows[0]), int(rows[-1]) + 1),
        slice(int(cols[0]), int(cols[-1]) + 1),
    )
    return lat, lon, cut


def _bilinear(
    values: Grid,
    rows: NDArray[np.int64],
    cols: NDArray[np.int64],
    want_rows: NDArray[np.int64],
    want_cols: NDArray[np.int64],
) -> Grid:
    """Interpolate along columns within each control row, then along rows."""
    across = np.stack([np.interp(want_cols, cols, row) for row in values])
    return np.stack(
        [np.interp(want_rows, rows, across[:, j]) for j in range(len(want_cols))],
        axis=1,
    )


def warp_swath(
    channel: NDArray[np.uint8],
    lat_deg: Grid,
    lon_deg: Grid,
    *,
    box: Bounds | None = None,
) -> PlacedSwath:
    """Warp a swath, whose pixels' positions are known, onto a map's grid.

    The picture's pixel is the swath's own median pixel on the ground, so the
    warp neither invents detail nor throws it away at nadir. With ``box``, the
    picture is that box, a published area's, with its north-west corner at the
    box's and pixels square at the box's centre latitude, as Stage 38 grids an
    archive scene (D-373); what the swath did not reach is transparent.
    Without it, the picture is the swath's own extent.

    Raises:
        ValueError: The arrays differ in shape.
    """
    if channel.shape != lat_deg.shape or channel.shape != lon_deg.shape:
        raise ValueError("channel, lat_deg and lon_deg must share one shape")
    resolution_km = _median_step_km(lat_deg, lon_deg)
    if box is None:
        box = Bounds(
            float(lon_deg.min()),
            float(lat_deg.min()),
            float(lon_deg.max()),
            float(lat_deg.max()),
        )
    west, south, east, north = box.west, box.south, box.east, box.north
    centre = math.radians((south + north) / 2.0)
    dy = resolution_km / _KM_PER_DEG
    dx = dy / math.cos(centre)
    width = max(1, math.ceil((east - west) / dx))
    height = max(1, math.ceil((north - south) / dy))
    if max(width, height) > MAX_SIDE_PX:
        raise ValueError(
            f"a {width} by {height} picture is over {MAX_SIDE_PX} pixels a side"
        )
    transform = (dx, 0.0, west, 0.0, -dy, north)

    source = np.stack([channel, np.full_like(channel, _OPAQUE)])
    placed = np.zeros((2, height, width), dtype=np.uint8)
    reproject(
        source,
        placed,
        src_crs=CRS.from_string(WGS84),
        src_geoloc_array=np.stack([_corners(lon_deg), _corners(lat_deg)]),
        dst_transform=Affine(*transform),
        dst_crs=CRS.from_string(WGS84),
        resampling=Resampling.bilinear,
        init_dest_nodata=False,
    )
    inside = np.outer(
        _inside_share(north - south, dy, height), _inside_share(east - west, dx, width)
    )
    share = float(np.sum(placed[1] / _OPAQUE * inside) / np.sum(inside))
    covered = placed[1] >= _HALF_COVERED
    placed[0] = np.where(covered, placed[0], 0)
    placed[1] = np.where(covered, _OPAQUE, 0)
    return PlacedSwath(
        gray_alpha=placed,
        transform=transform,
        resolution_m=resolution_km * 1000.0,
        covered_share=share,
    )


def _corners(centres: Grid) -> Grid:
    """Each pixel's top-left corner, from the positions of pixel centres.

    GDAL's geolocation arrays place a pixel by its top-left corner, and ours
    are centres; handing it centres shifts the picture half a pixel along both
    of the swath's axes. The corner is half a pixel back along each, by the
    local slope of the positions.
    """
    along_rows, along_cols = np.gradient(centres)
    return np.asarray(centres - 0.5 * along_rows - 0.5 * along_cols, dtype=np.float64)


def _inside_share(span: float, step: float, count: int) -> Grid:
    """How much of each of ``count`` cells of ``step`` lies within ``span``."""
    starts = np.arange(count) * step
    return np.clip((span - starts) / step, 0.0, 1.0)


def _median_step_km(lat_deg: Grid, lon_deg: Grid) -> float:
    """The swath's median distance between neighbouring pixels, both ways."""
    lat = np.radians(lat_deg)
    lon = np.radians(lon_deg)
    steps = []
    for axis in (0, 1):
        d_lat = np.diff(lat, axis=axis)
        d_lon = np.diff(lon, axis=axis)
        mid = (lat[:-1, :] if axis == 0 else lat[:, :-1]) + d_lat / 2
        north = d_lat * _EARTH_KM
        east = d_lon * np.cos(mid) * _EARTH_KM
        steps.append(np.hypot(north, east).ravel())
    return float(np.median(np.concatenate(steps)))
