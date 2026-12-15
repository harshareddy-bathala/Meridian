"""A received scene's caption, ``imagery-caption-received-1``, and its alt text.

It says what the picture is (which station received it, from which satellite,
instrument and channel, when), where it is and at what pixel size, how it was
placed and how well that held, what the reception verdict made of it, the
markers in the archive caption's own words, and that it is Meridian's own
reception rather than an archive's.

**The D-303 pattern**, as ``imagery-caption-1``: a function of its facts alone,
never edited once released; a test pins its digest on fixed facts.

**Doubt is said first.** An ``unverified`` placement is the caption's second
sentence, before the verdict or the markers, because a reader who trusts the
graticule of such a picture is misled by everything after it (D-394, D-406).

Record-only: stdlib, no image library (D-371).

Reference: docs/DECISIONS.md D-303, D-394, D-406.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from meridian_ingest.imagery.caption import CaptionFacts, marked
from meridian_ingest.imagery.model import Bounds, Placement, ReceptionVerdict
from meridian_ingest.imagery.model_checks import RECEIVED_TEMPLATES

__all__ = [
    "RECEIVED_CAPTION_TEMPLATE",
    "RECEIVED_TEMPLATE_SHA256",
    "ReceivedCaptionFacts",
    "received_caption",
]

RECEIVED_CAPTION_TEMPLATE = "imagery-caption-received-1"
RECEIVED_TEMPLATE_SHA256 = RECEIVED_TEMPLATES[RECEIVED_CAPTION_TEMPLATE]
"""The template's fingerprint: the digest of its caption of the reference facts
``tests/unit/test_imagery_received.py`` pins (D-375)."""


@dataclass(frozen=True, slots=True)
class ReceivedCaptionFacts:
    """Everything a received caption says, and nothing it would look up."""

    area_label: str
    station_id: str
    platform: str
    instrument: str
    channel: str
    """The channel drawn, as a reader would name it: ``channel 2 (0.7–1.1 µm)``."""
    acquired_at: datetime
    bounds: Bounds
    resolution_m: float
    placement: Placement
    verdict: ReceptionVerdict | None
    markers: CaptionFacts
    """The area, fire and place facts, said as the archive caption says them."""
    credit: str


def received_caption(facts: ReceivedCaptionFacts) -> str:
    """The caption of ``imagery-caption-received-1``, in plain text."""
    sentences = (
        _what(facts),
        _placement(facts.placement),
        _where(facts),
        _decoder(facts.placement),
        _verdict(facts.verdict),
        marked(facts.markers),
        f"{facts.credit}, not taken from an archive",
    )
    return " ".join(_ended(one) for one in sentences)


def _what(facts: ReceivedCaptionFacts) -> str:
    at = facts.acquired_at.astimezone(UTC)
    return (
        f"Image of {facts.area_label} received by Meridian station "
        f"{facts.station_id} from {facts.platform}'s {facts.instrument}, "
        f"{facts.channel}, on {at.day} {at:%B %Y} at {at:%H:%M} UTC"
    )


def _placement(placement: Placement) -> str:
    epoch = placement.element_set_epoch.astimezone(UTC)
    if placement.verdict == "unverified":
        return (
            f"Placement unverified: {placement.reason}. Read its graticule and "
            "markers as approximate"
        )
    return (
        "Placed from the orbit it was flown on, with the element set of "
        f"{epoch.day} {epoch:%B %Y} {epoch:%H:%M} UTC and the decoder's line "
        f"times, and checked against a coastline map: {placement.reason}"
    )


def _where(facts: ReceivedCaptionFacts) -> str:
    box = facts.bounds
    return (
        f"It covers {_lat(box.south)} to {_lat(box.north)} and {_lon(box.west)} "
        f"to {_lon(box.east)}, and its files keep {facts.resolution_m:,.0f} m "
        "pixels, the swath's own spacing on the ground"
    )


def _decoder(placement: Placement) -> str:
    if placement.decoder_p95_km is None:
        return "The decoder's own placement was not compared, as none was exported"
    return (
        "The decoder's own placement agrees to within "
        f"{placement.decoder_p95_km:.1f} km for 95% of points"
    )


def _verdict(verdict: ReceptionVerdict | None) -> str:
    if verdict is None:
        return "No reception verdict has been computed for this pass yet"
    return (
        "The reception verdict puts the chance that this pass is usable at "
        f"{verdict.probability_usable:.0%}, from its {verdict.route} model"
    )


def _lat(value: float) -> str:
    return f"{abs(value):.2f}°{'N' if value >= 0 else 'S'}"


def _lon(value: float) -> str:
    return f"{abs(value):.2f}°{'E' if value >= 0 else 'W'}"


def _ended(sentence: str) -> str:
    return sentence if sentence.endswith(".") else sentence + "."
