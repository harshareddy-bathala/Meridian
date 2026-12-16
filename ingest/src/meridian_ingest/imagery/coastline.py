"""How far a placed image's coastlines sit from where the map says they are.

A received image is placed from the orbit flown and nominal nadir (D-394). This
measures how far that placement is from the truth, using the one reference an
LRPT image carries everywhere it sees the sea: the coast. It never assumes an
error, and never reports one it could not measure.

**What is compared.** The land polygons, rasterised at about half a pixel and
sampled at each pixel's placed position, give the land and sea the placement
predicts. The image, split at its Otsu threshold, gives the land and sea it
shows (near-infrared: water is dark). Along profiles in both directions, along
each scan line and along the track, every predicted coast crossing is matched
to the observed edge going the same way (sea to land, or land to sea).

**What a residual means.** A coastline reveals only the error across itself:
slide an image along a straight coast and nothing changes. So a crossing is used
only where the coast cuts the profile steeply, and its offset is reported as
the component across the coast, in km. It is not a two-dimensional error, and
the summary never calls it one.

**What is left unmatched, rather than guessed.** A crossing with no observed edge
within reach, or more than one (cloud over the sea looks like land), or another
predicted crossing too close to tell apart. These are counted, so a placement
judged on few or one-sided matches says so (D-394).

Reference: docs/DECISIONS.md D-394.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from rasterio.features import rasterize
from rasterio.transform import from_origin

from meridian_ingest.imagery.model_reception import (
    CONSISTENT_MAX_P95_KM,
    CONSISTENT_MIN_MATCHES,
    CONSISTENT_MIN_STRIPS,
)

__all__ = [
    "MIN_MATCHES",
    "SWATH_BINS",
    "WARN_P95_KM",
    "CoastlineCheck",
    "check_coastline",
]

WARN_P95_KM = CONSISTENT_MAX_P95_KM
"""Provisional: above this at the 95th percentile, placement is unverified."""

MIN_MATCHES = CONSISTENT_MIN_MATCHES
"""Fewer matched crossings than this cannot vouch for a placement."""

SWATH_BINS = 5
MIN_BINS = CONSISTENT_MIN_STRIPS
"""Matches must fall in at least this many of the swath's five strips. The
three bars are the manifest's too, so no reader accepts what this refuses."""

REACH_KM = 30.0
"""How far from a predicted crossing an observed edge is looked for."""

MIN_STEEPNESS = 0.7
"""The profile's share of the coast's normal: about 45° or steeper."""

_EARTH_KM = 6371.0088
_CELL_DEG = 0.005
_HALF_TURN_DEG = 180.0
_MAX_CELLS = 40_000_000

Grid = NDArray[np.float64]
Channel = NDArray[np.uint8] | NDArray[np.uint16] | NDArray[np.float64]
"""A decoded channel: 8 or 16 bits, or already calibrated to floats."""
Mask = NDArray[np.bool_]


@dataclass(frozen=True, slots=True)
class CoastlineCheck:
    """One image's coastline evidence, and the verdict it supports."""

    matched: int
    unmatched: int
    residuals_km: tuple[float, ...]
    median_km: float | None
    p95_km: float | None
    bins_covered: int
    verdict: str
    """``consistent`` or ``unverified``; never a claim of measured accuracy."""
    reason: str


def check_coastline(
    image: Channel,
    lat_deg: Grid,
    lon_deg: Grid,
    land: Sequence[Mapping[str, object]],
    *,
    every: int = 8,
) -> CoastlineCheck:
    """Compare the coasts an image shows with where its placement puts them.

    Args:
        image: One near-infrared channel, rows by columns.
        lat_deg: Each pixel's placed latitude, same shape.
        lon_deg: Each pixel's placed longitude, same shape.
        land: Land polygons as GeoJSON geometries, longitude first.
        every: Profiles are taken every this many rows and columns.

    Raises:
        ValueError: The arrays differ in shape, or the image spans the
            antimeridian, which this check does not handle.
    """
    if image.shape != lat_deg.shape or image.shape != lon_deg.shape:
        raise ValueError("image, lat_deg and lon_deg must share one shape")
    predicted = _predicted_land(lat_deg, lon_deg, land)
    observed = _smoothed(np.asarray(image, dtype=np.float64)) > _otsu(image)
    normal_row, normal_col = _coast_normal(predicted)

    residuals: list[float] = []
    columns: list[int] = []
    unmatched = 0
    profiles = [("row", index) for index in range(0, image.shape[0], every)]
    profiles += [("col", index) for index in range(0, image.shape[1], every)]
    for axis, index in profiles:
        take = (index, slice(None)) if axis == "row" else (slice(None), index)
        steep = np.abs(normal_col[take] if axis == "row" else normal_row[take])
        found, missed = _profile_matches(
            predicted[take], observed[take], lat_deg[take], lon_deg[take], steep
        )
        unmatched += missed
        for position, residual in found:
            residuals.append(residual)
            columns.append(position if axis == "row" else index)
    return _summary(residuals, columns, unmatched, image.shape[1])


def _predicted_land(
    lat_deg: Grid, lon_deg: Grid, land: Sequence[Mapping[str, object]]
) -> Mask:
    """The land the placement predicts under each pixel."""
    west, east = float(np.nanmin(lon_deg)), float(np.nanmax(lon_deg))
    south, north = float(np.nanmin(lat_deg)), float(np.nanmax(lat_deg))
    if east - west > _HALF_TURN_DEG:
        raise ValueError("an image spanning the antimeridian is not handled")
    cell = _CELL_DEG
    while ((east - west) / cell + 2) * ((north - south) / cell + 2) > _MAX_CELLS:
        cell *= 2.0
    width = math.ceil((east - west) / cell) + 2
    height = math.ceil((north - south) / cell) + 2
    transform = from_origin(west - cell, north + cell, cell, cell)
    raster = rasterize(
        [(geometry, 1) for geometry in land],
        out_shape=(height, width),
        transform=transform,
        fill=0,
        dtype="uint8",
    )
    rows = np.clip(((north + cell - lat_deg) / cell).astype(int), 0, height - 1)
    cols = np.clip(((lon_deg - (west - cell)) / cell).astype(int), 0, width - 1)
    return np.asarray(raster[rows, cols] == 1)


def _smoothed(values: Grid) -> Grid:
    """A 3 by 3 mean, so a single noisy pixel makes no edge."""
    padded = np.pad(values, 1, mode="edge")
    total = sum(
        padded[1 + dr : 1 + dr + values.shape[0], 1 + dc : 1 + dc + values.shape[1]]
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
    )
    return np.asarray(total, dtype=np.float64) / 9.0


def _otsu(image: Channel) -> float:
    """The grey level that best splits the image into two classes (Otsu, 1979)."""
    values = np.asarray(image, dtype=np.float64).ravel()
    counts, edges = np.histogram(values, bins=256)
    centres = (edges[:-1] + edges[1:]) / 2.0
    weight = np.cumsum(counts)
    mean = np.cumsum(counts * centres)
    total, grand = weight[-1], mean[-1]
    below, above = weight, total - weight
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (grand * below - total * mean) ** 2 / (below * above)
    between = np.where((below > 0) & (above > 0), between, -1.0)
    # Every level in an empty gap between the two modes splits the image the
    # same way, so the best score is a plateau: take its middle, not its edge.
    best = np.flatnonzero(between >= between.max() * (1.0 - 1e-9))
    return float(centres[best].mean())


def _coast_normal(predicted: Mask) -> tuple[Grid, Grid]:
    """Unit vectors across the predicted coast, in row and column steps."""
    smooth = _smoothed(_smoothed(predicted.astype(np.float64)))
    d_row, d_col = np.gradient(smooth)
    length = np.hypot(d_row, d_col)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (
            np.where(length > 0, d_row / length, 0.0),
            np.where(length > 0, d_col / length, 0.0),
        )


def _transitions(mask: Mask) -> list[tuple[int, int]]:
    """Where a profile changes class: index before the change, and +1 into land."""
    change = np.flatnonzero(mask[1:] != mask[:-1])
    return [(int(i), 1 if mask[i + 1] else -1) for i in change]


def _profile_matches(
    predicted: Mask,
    observed: Mask,
    lat_deg: Grid,
    lon_deg: Grid,
    steepness: Grid,
) -> tuple[list[tuple[int, float]], int]:
    """Matched crossings on one profile, each as (index, km), and how many missed."""
    along = _along_km(lat_deg, lon_deg)
    if not np.all(np.isfinite(along)):
        return [], 0
    seen = _transitions(observed)
    expected = _transitions(predicted)
    found: list[tuple[int, float]] = []
    missed = 0
    for n, (at, direction) in enumerate(expected):
        lonely = all(
            abs(along[other] - along[at]) > REACH_KM
            for m, (other, _) in enumerate(expected)
            if m != n
        )
        if steepness[at] < MIN_STEEPNESS:
            continue  # a grazing crossing says nothing across the coast
        if not lonely:
            missed += 1
            continue
        near = [
            o
            for o, d in seen
            if d == direction and abs(along[o] - along[at]) <= REACH_KM
        ]
        if len(near) != 1:
            missed += 1
            continue
        along_km = _distance_km(lat_deg, lon_deg, at, near[0])
        found.append((at, along_km * float(steepness[at])))
    return found, missed


def _along_km(lat_deg: Grid, lon_deg: Grid) -> Grid:
    """Ground distance from a profile's first pixel to each pixel, along it.

    Measured pixel by pixel, so the reach is 30 km on the ground however
    unevenly the swath samples it: a profile's median step would let the reach
    stretch wherever pixels are far apart, as they are toward a scan's edge.
    """
    lat, lon = np.radians(lat_deg), np.radians(lon_deg)
    d_lat, d_lon = np.diff(lat), np.diff(lon)
    a = (
        np.sin(d_lat / 2) ** 2
        + np.cos(lat[:-1]) * np.cos(lat[1:]) * np.sin(d_lon / 2) ** 2
    )
    steps = 2 * _EARTH_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    return np.concatenate([[0.0], np.cumsum(steps)])


def _distance_km(lat_deg: Grid, lon_deg: Grid, one: int, other: int) -> float:
    """Great-circle distance between two pixels of a profile (haversine)."""
    lat1, lat2 = math.radians(lat_deg[one]), math.radians(lat_deg[other])
    d_lat = lat2 - lat1
    d_lon = math.radians(lon_deg[other] - lon_deg[one])
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    )
    return 2 * _EARTH_KM * math.asin(math.sqrt(min(1.0, a)))


def _summary(
    residuals: list[float], columns: list[int], unmatched: int, width: int
) -> CoastlineCheck:
    """The verdict the matches support, and why."""
    bins = {min(SWATH_BINS - 1, column * SWATH_BINS // width) for column in columns}
    if not residuals:
        reason = "no coastline crossing could be matched in this image"
        return CoastlineCheck(0, unmatched, (), None, None, 0, "unverified", reason)
    values = np.asarray(residuals)
    median, p95 = float(np.median(values)), float(np.percentile(values, 95))
    if len(residuals) < MIN_MATCHES:
        verdict, reason = "unverified", f"only {len(residuals)} coastline matches"
    elif len(bins) < MIN_BINS:
        verdict = "unverified"
        reason = f"matches cover {len(bins)} of the swath's {SWATH_BINS} strips"
    elif p95 > WARN_P95_KM:
        verdict = "unverified"
        reason = f"95% of coast offsets within {p95:.1f} km, over {WARN_P95_KM:g} km"
    else:
        verdict = "consistent"
        reason = f"95% of coast offsets within {p95:.1f} km of the map"
    return CoastlineCheck(
        matched=len(residuals),
        unmatched=unmatched,
        residuals_km=tuple(residuals),
        median_km=median,
        p95_km=p95,
        bins_covered=len(bins),
        verdict=verdict,
        reason=reason,
    )
