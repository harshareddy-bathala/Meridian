"""A received pass, placed once, made into one scene per published area it covers.

The pass is placed once: each pixel's position from the orbit flown and the
scan (D-394), and the coastline check over the whole swath, whose result every
scene of the pass states as its placement. Then, for each published area, the
swath is warped straight onto that area's box, on the grid Stage 38 gives an
archive scene there (D-373); an area the swath covers less than half of, by
area, gets no scene (D-406).

Each scene is drawn, marked and rendered by Stage 38's own code, so a received
scene has the same files, tiles, graticule and markers as an archive one. What
differs is what it states: its own source, its own caption template, and the
reception it came from, in an ``imagery-manifest-2`` manifest.

**Only a measured reception is published.** Whether it is measured is the
observation's to say, never the product file's (D-392); a pass marked
simulated is refused here as well as by whatever selects it.

Reference: docs/DECISIONS.md D-373, D-394, D-406.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from meridian_ingest.imagery.annotate import SceneMarkers, annotate_scene
from meridian_ingest.imagery.areas import PublishedArea, PublishedAreas
from meridian_ingest.imagery.caption import CaptionFacts
from meridian_ingest.imagery.caption_received import (
    RECEIVED_CAPTION_TEMPLATE,
    RECEIVED_TEMPLATE_SHA256,
    ReceivedCaptionFacts,
    received_caption,
)
from meridian_ingest.imagery.coastline import CoastlineCheck
from meridian_ingest.imagery.model import (
    RECEIVED_MANIFEST_SCHEMA,
    ImageryManifest,
    Input,
    MalformedImageryError,
    Placement,
    Reception,
)
from meridian_ingest.imagery.model_checks import RECEIVED_INPUTS
from meridian_ingest.imagery.model_reception import PlacementVerdict
from meridian_ingest.imagery.render import RenderedScene, render_composed
from meridian_ingest.imagery.scene import Scene
from meridian_ingest.imagery.sources import (
    RECEIVED_CLOUD_METHOD,
    RECEIVED_SOURCE,
    credit_for,
)
from meridian_ingest.imagery.swath import warp_swath
from meridian_ingest.raw_store import RawStore

__all__ = [
    "MIN_COVERED",
    "NOT_REBUILT",
    "PASS_INPUTS",
    "ReceivedPass",
    "build_received_scene",
    "placement_of",
]

MIN_COVERED = 0.5
"""The share of an area's box a pass must cover for the area to get a scene."""

PASS_INPUTS = RECEIVED_INPUTS
"""What a pass's inputs must name, each by digest, for its scenes to be rebuilt
from them and a snapshot alone (rule 8, D-406)."""

NOT_REBUILT = (
    "a received scene is rebuilt from its product, its element set and a "
    "database snapshot, through the decoder's own line times; reading those "
    "from a product arrives with station 001's first decoded pass (D-394), and "
    "until then this verify does not claim to have rebuilt one (D-406)"
)
"""What ``imagery verify`` says of a received scene, instead of a rebuild."""

Grid = NDArray[np.float64]


@dataclass(frozen=True)
class ReceivedPass:
    """A placed pass: its picture, where each pixel is, and what it came from."""

    channel: NDArray[np.uint8]
    """One channel, rows by columns, cut to its control grid's span."""
    lat_deg: Grid
    lon_deg: Grid
    acquired_at: datetime
    """The first line's time, from the decoder."""
    platform: str
    """The satellite as a reader names it: ``Meteor-M N2-4``."""
    channel_name: str
    reception: Reception
    inputs: tuple[Input, ...]
    """The product, element set, observation and coastline map, by digest."""
    simulated: bool
    """The observation's own flag, stated by the caller: never assumed false."""

    def __post_init__(self) -> None:
        """Refuse a pass no scene may be made from."""
        if self.simulated is not False:
            raise ValueError("only a measured reception is published (D-406)")
        if not self.channel.shape == self.lat_deg.shape == self.lon_deg.shape:
            raise ValueError("channel, lat_deg and lon_deg must share one shape")
        if self.acquired_at.utcoffset() is None:
            raise ValueError("acquired_at must carry a time zone")
        # Captions, credit years and manifests all say UTC: make it so here.
        object.__setattr__(self, "acquired_at", self.acquired_at.astimezone(UTC))
        kinds = [one.kind for one in self.inputs]
        missing = PASS_INPUTS - set(kinds)
        if missing:
            raise ValueError(f"a pass names its {sorted(missing)} among its inputs")
        if sorted(kinds) != sorted(PASS_INPUTS):
            raise ValueError(f"a pass names each of {sorted(PASS_INPUTS)} once")


def placement_of(
    check: CoastlineCheck,
    element_set_epoch: datetime,
    *,
    decoder_p95_km: float | None = None,
) -> Placement:
    """The placement a pass's scenes state, from its coastline check."""
    if element_set_epoch.utcoffset() is None:
        raise ValueError("element_set_epoch must carry a time zone")
    verdict: PlacementVerdict = (
        "consistent" if check.verdict == "consistent" else "unverified"
    )
    return Placement(
        verdict=verdict,
        reason=check.reason,
        matched=check.matched,
        unmatched=check.unmatched,
        median_km=check.median_km,
        p95_km=check.p95_km,
        strips_covered=check.bins_covered,
        decoder_p95_km=decoder_p95_km,
        line_times="decoder",
        element_set_epoch=element_set_epoch.astimezone(UTC),
    )


def build_received_scene(  # noqa: PLR0913 — the pass, the area, and its markers' sources
    store: RawStore,
    passed: ReceivedPass,
    directory: Path,
    *,
    area: PublishedArea,
    published: PublishedAreas,
    summary_path: Path,
    gazetteer: str | None = None,
) -> ImageryManifest | None:
    """Render the pass's scene of ``area`` into ``directory``, and its manifest.

    Returns:
        The manifest; or ``None``, writing nothing, when the pass covers less
        than :data:`MIN_COVERED` of the area's box.

    Raises:
        FileExistsError: ``directory`` is already there.
    """
    if area not in published.areas:
        message = f"area {area.area_id} is not an area the summary publishes as given"
        raise MalformedImageryError(message)
    placed = warp_swath(passed.channel, passed.lat_deg, passed.lon_deg, box=area.bounds)
    if placed.covered_share < MIN_COVERED:
        return None
    gray, alpha = placed.gray_alpha
    scene = Scene(
        rgba=np.stack([gray, gray, gray, alpha]),
        transform=placed.transform,
        source=RECEIVED_SOURCE,
        acquired_at=passed.acquired_at,
        resolution_m=placed.resolution_m,
        raw_paths=(),
    )
    markers = annotate_scene(
        store,
        summary_path,
        published,
        area,
        acquired_at=passed.acquired_at,
        gazetteer=gazetteer,
    )
    rendered = render_composed(
        scene, directory, markers=markers.annotations, credits=markers.credits
    )
    credit = credit_for(RECEIVED_SOURCE, passed.acquired_at.year)
    reception = passed.reception
    text = received_caption(
        ReceivedCaptionFacts(
            area_label=area.label,
            station_id=reception.station_id,
            platform=passed.platform,
            instrument=RECEIVED_SOURCE.instrument,
            channel=passed.channel_name,
            acquired_at=passed.acquired_at,
            bounds=rendered.bounds,
            resolution_m=rendered.resolution_m,
            placement=reception.placement,
            verdict=reception.verdict,
            markers=_marker_facts(area, passed, rendered, markers, credit),
            credit=credit,
        )
    )
    return ImageryManifest(
        area_id=area.area_id,
        area_label=area.label,
        source_id=RECEIVED_SOURCE.source_id,
        source_class=RECEIVED_SOURCE.source_class,
        platform=passed.platform,
        instrument=RECEIVED_SOURCE.instrument,
        acquired_at=passed.acquired_at,
        bounds=rendered.bounds,
        pixel_size_deg=rendered.pixel_size_deg,
        resolution_m=rendered.resolution_m,
        cloud_fraction=None,
        cloud_method=RECEIVED_CLOUD_METHOD,
        rendering=RECEIVED_SOURCE.rendering,
        zoom_min=rendered.zoom_min,
        zoom_max=rendered.zoom_max,
        credit=credit,
        licence=RECEIVED_SOURCE.licence,
        caption=text,
        caption_template=RECEIVED_CAPTION_TEMPLATE,
        annotations=markers.annotations,
        inputs=(
            *passed.inputs,
            *markers.inputs,
            Input("template", RECEIVED_CAPTION_TEMPLATE, RECEIVED_TEMPLATE_SHA256),
        ),
        files=rendered.files,
        reception=reception,
        schema=RECEIVED_MANIFEST_SCHEMA,
    )


def _marker_facts(
    area: PublishedArea,
    passed: ReceivedPass,
    rendered: RenderedScene,
    markers: SceneMarkers,
    credit: str,
) -> CaptionFacts:
    """The facts the shared marker sentence reads; the rest say what is true."""
    places = markers.places
    return CaptionFacts(
        area_label=area.label,
        source_class=RECEIVED_SOURCE.source_class,
        platform=passed.platform,
        instrument=RECEIVED_SOURCE.instrument,
        acquired_at=passed.acquired_at,
        bounds=rendered.bounds,
        resolution_m=rendered.resolution_m,
        cloud_fraction=None,
        cloud_method=RECEIVED_CLOUD_METHOD,
        credit=credit,
        changes=markers.changes,
        fire_days=markers.fires.days,
        fire_days_held=markers.fires.held,
        fires_detected=markers.fires.detected,
        fires_shown=len(markers.fires.annotations),
        gazetteer=places.named_by,
        places_named_by=None if places.raw_path is None else places.named_by,
        places=len(places.places),
    )
