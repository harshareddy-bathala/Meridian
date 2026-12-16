"""The received caption: its template pinned, its times said in UTC (D-406).

Reference: docs/DECISIONS.md D-303, D-406.
"""

from __future__ import annotations

import dataclasses
import hashlib
from datetime import UTC, date, datetime, timedelta, timezone

from meridian_ingest.imagery.caption import CaptionFacts
from meridian_ingest.imagery.caption_received import (
    RECEIVED_TEMPLATE_SHA256,
    ReceivedCaptionFacts,
    received_caption,
)
from meridian_ingest.imagery.model import Bounds, Placement, ReceptionVerdict

REFERENCE_FACTS = ReceivedCaptionFacts(
    area_label="Chennai coast",
    station_id="station-001",
    platform="Meteor-M N2-4",
    instrument="MSU-MR",
    channel="channel 2 (0.7–1.1 µm)",
    acquired_at=datetime(2027, 1, 12, 4, 31, tzinfo=UTC),
    bounds=Bounds(80.1, 12.9, 80.4, 13.2),
    resolution_m=1050.0,
    placement=Placement(
        verdict="consistent",
        reason="95% of coast offsets within 1.6 km of the map",
        matched=58,
        unmatched=11,
        median_km=0.7,
        p95_km=1.6,
        strips_covered=5,
        decoder_p95_km=None,
        line_times="decoder",
        element_set_epoch=datetime(2027, 1, 11, 18, 0, tzinfo=UTC),
    ),
    verdict=ReceptionVerdict(0.87, "full", "verdict-1"),
    markers=CaptionFacts(
        area_label="Chennai coast",
        source_class="received",
        platform="Meteor-M N2-4",
        instrument="MSU-MR",
        acquired_at=datetime(2027, 1, 12, 4, 31, tzinfo=UTC),
        bounds=Bounds(80.1, 12.9, 80.4, 13.2),
        resolution_m=1050.0,
        cloud_fraction=None,
        cloud_method="none",
        credit="Received by Meridian from Meteor-M's open LRPT broadcast (2027)",
        changes=0,
        fire_days=(date(2027, 1, 11), date(2027, 1, 12)),
        fire_days_held=(),
        fires_detected=0,
        fires_shown=0,
        gazetteer="GeoNames",
        places_named_by=None,
        places=0,
    ),
    credit="Received by Meridian from Meteor-M's open LRPT broadcast (2027)",
)


def test_the_received_caption_template_is_pinned() -> None:
    """A changed sentence is a new template version, never an edit (D-303)."""
    written = received_caption(REFERENCE_FACTS)

    assert hashlib.sha256(written.encode()).hexdigest() == RECEIVED_TEMPLATE_SHA256


def test_a_time_given_in_another_zone_is_said_in_utc() -> None:
    """A +05:30 pass at 00:20Z is 00:20 UTC, not 05:50 (Codex, S-7)."""
    india = timezone(timedelta(hours=5, minutes=30))
    acquired = datetime(2027, 1, 12, 4, 31, tzinfo=UTC).astimezone(india)
    epoch = datetime(2027, 1, 11, 18, 0, tzinfo=UTC).astimezone(india)
    facts = dataclasses.replace(
        REFERENCE_FACTS,
        acquired_at=acquired,
        placement=dataclasses.replace(
            REFERENCE_FACTS.placement, element_set_epoch=epoch
        ),
    )

    assert received_caption(facts) == received_caption(REFERENCE_FACTS)
