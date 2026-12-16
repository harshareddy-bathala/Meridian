"""What a received scene says about the reception it came from (D-406).

An archive scene is credited to the archive. A scene Meridian's own station
received is credited to the reception: which station, which observation and
revision, what the reception verdict made of it, and how well the picture is
placed on the ground. That is this record, carried in the manifest exactly
when its source class is ``received`` and absent otherwise, so no archive
scene's manifest changes by a byte.

**Placement is evidence, not a claim.** The coastline check's verdict is
``consistent`` or ``unverified`` and states the offsets it measured; the
decoder's own placement, when the decoder exports one, is compared separately,
and until then ``decoder_p95_km`` is null — missing, never zero (D-394).

Reference: docs/DECISIONS.md D-260, D-394, D-406.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from meridian_ingest.imagery import model_checks as check

__all__ = [
    "LINE_TIME_SOURCES",
    "PLACEMENT_VERDICTS",
    "VERDICT_ROUTES",
    "Placement",
    "PlacementVerdict",
    "Reception",
    "ReceptionVerdict",
]

PlacementVerdict = Literal["consistent", "unverified"]
PLACEMENT_VERDICTS: tuple[PlacementVerdict, ...] = ("consistent", "unverified")

VerdictRoute = Literal["full", "snr", "outcome"]
VERDICT_ROUTES: tuple[VerdictRoute, ...] = ("full", "snr", "outcome")
"""Which of the reception verdict's three models scored it (D-261)."""

LineTimeSource = Literal["decoder"]
LINE_TIME_SOURCES: tuple[LineTimeSource, ...] = ("decoder",)
"""Where the per-line times came from. Only the decoder's own: a time inferred
from the pass window and the line count is not a line time (D-394)."""

_FRACTION_MAX = 1.0
CONSISTENT_MIN_MATCHES = 20
"""Fewer matched coast crossings than this cannot vouch for a placement."""
CONSISTENT_MIN_STRIPS = 3
"""Matches must fall in at least this many of the swath's five strips."""
CONSISTENT_MAX_P95_KM = 10.0
"""Provisional: above this at the 95th percentile, placement is unverified."""
OBSERVATION_ID = re.compile(r"ob_[0-9a-f]{12}")
"""The public observation id, derived from the assignment and revision (D-027)."""


def derived_observation_id(assignment_id: str, revision: int) -> str:
    """The id migration 0005's ``observation_id()`` gives this revision."""
    digest = hashlib.sha256(f"{assignment_id}:{revision}".encode()).hexdigest()
    return f"ob_{digest[:12]}"


@dataclass(frozen=True)
class ReceptionVerdict:
    """The reception verdict as stored for the observation's revision."""

    probability_usable: float
    route: VerdictRoute
    method: str

    def __post_init__(self) -> None:
        """Refuse a record that breaks one of this module's rules."""
        p = check.number(self.probability_usable, "probability_usable")
        if not 0.0 <= p <= _FRACTION_MAX:
            raise check.fail("probability_usable must lie in [0, 1]")
        if self.route not in VERDICT_ROUTES:
            raise _not_one_of(self.route, VERDICT_ROUTES, "route")
        check.text(self.method, "method", maximum=60)

    def to_json(self) -> dict[str, object]:
        """The record as JSON-native values, in the shape it is published."""
        return {
            "probability_usable": self.probability_usable,
            "route": self.route,
            "method": self.method,
        }

    @classmethod
    def from_json(cls, stored: object) -> ReceptionVerdict:
        """Read the record back, refusing a field this version does not know."""
        fields = check.fields(
            stored, frozenset({"probability_usable", "route", "method"}), "verdict"
        )
        route = fields["route"]
        if route not in VERDICT_ROUTES:
            raise _not_one_of(route, VERDICT_ROUTES, "route")
        return cls(
            check.number(fields["probability_usable"], "probability_usable"),
            route,
            check.text(fields["method"], "method"),
        )


@dataclass(frozen=True)
class Placement:
    """How the picture was placed on the ground, and how well that held."""

    verdict: PlacementVerdict
    reason: str
    matched: int
    unmatched: int
    median_km: float | None
    p95_km: float | None
    strips_covered: int
    decoder_p95_km: float | None
    """The decoder's own placement against ours; null until one is exported."""
    line_times: LineTimeSource
    element_set_epoch: datetime

    def __post_init__(self) -> None:
        """Refuse a record that breaks one of this module's rules."""
        if self.verdict not in PLACEMENT_VERDICTS:
            raise _not_one_of(self.verdict, PLACEMENT_VERDICTS, "placement")
        check.text(self.reason, "reason", maximum=200)
        check.integer(self.matched, "matched")
        check.integer(self.unmatched, "unmatched")
        check.integer(self.strips_covered, "strips_covered")
        for name in ("median_km", "p95_km", "decoder_p95_km"):
            value = getattr(self, name)
            if value is not None and not check.number(value, name) >= 0:
                raise check.fail(f"{name} must not be negative")
        if (self.p95_km is None) != (self.median_km is None):
            raise check.fail("median_km and p95_km are both measured or both null")
        if self.verdict == "consistent" and not _vouches(self):
            raise check.fail(
                "a consistent placement states what it measured, and it is enough"
            )
        if self.line_times not in LINE_TIME_SOURCES:
            raise _not_one_of(self.line_times, LINE_TIME_SOURCES, "line_times")
        check.instant(self.element_set_epoch, "element_set_epoch")

    def to_json(self) -> dict[str, object]:
        """The record as JSON-native values, in the shape it is published."""
        return {
            "verdict": self.verdict,
            "reason": self.reason,
            "matched": self.matched,
            "unmatched": self.unmatched,
            "median_km": self.median_km,
            "p95_km": self.p95_km,
            "strips_covered": self.strips_covered,
            "decoder_p95_km": self.decoder_p95_km,
            "line_times": self.line_times,
            "element_set_epoch": check.instant(
                self.element_set_epoch, "element_set_epoch"
            ),
        }

    @classmethod
    def from_json(cls, stored: object) -> Placement:
        """Read the record back, refusing a field this version does not know."""
        fields = check.fields(stored, _PLACEMENT_FIELDS, "placement")
        verdict, line_times = fields["verdict"], fields["line_times"]
        if verdict not in PLACEMENT_VERDICTS:
            raise _not_one_of(verdict, PLACEMENT_VERDICTS, "placement")
        if line_times not in LINE_TIME_SOURCES:
            raise _not_one_of(line_times, LINE_TIME_SOURCES, "line_times")
        return cls(
            verdict=verdict,
            reason=check.text(fields["reason"], "reason"),
            matched=check.integer(fields["matched"], "matched"),
            unmatched=check.integer(fields["unmatched"], "unmatched"),
            median_km=_optional(fields, "median_km"),
            p95_km=_optional(fields, "p95_km"),
            strips_covered=check.integer(fields["strips_covered"], "strips_covered"),
            decoder_p95_km=_optional(fields, "decoder_p95_km"),
            line_times=line_times,
            element_set_epoch=check.parse_instant(
                fields["element_set_epoch"], "element_set_epoch"
            ),
        )


_PLACEMENT_FIELDS = frozenset(
    {
        "verdict",
        "reason",
        "matched",
        "unmatched",
        "median_km",
        "p95_km",
        "strips_covered",
        "decoder_p95_km",
        "line_times",
        "element_set_epoch",
    }
)


@dataclass(frozen=True)
class Reception:
    """The reception a received scene came from."""

    station_id: str
    """The station's public id, as ``/api/v1/observations`` publishes it."""
    assignment_id: str
    """The pass the station was given: the same for every revision of it."""
    observation_id: str
    """The revision's own public id, ``ob_`` and twelve hex digits (D-027)."""
    revision: int
    verdict: ReceptionVerdict | None
    """Null when the revision has no verdict yet; never a guessed one."""
    placement: Placement

    def __post_init__(self) -> None:
        """Refuse a record that breaks one of this module's rules."""
        check.text(self.station_id, "station_id", maximum=60)
        check.text(self.assignment_id, "assignment_id", maximum=200)
        if not isinstance(self.observation_id, str) or not OBSERVATION_ID.fullmatch(
            self.observation_id
        ):
            raise check.fail("observation_id must be ob_ and twelve hex digits")
        check.integer(self.revision, "revision", minimum=1)
        if self.observation_id != derived_observation_id(
            self.assignment_id, self.revision
        ):
            raise check.fail("observation_id is not this assignment's revision")
        if self.verdict is not None and not isinstance(self.verdict, ReceptionVerdict):
            raise check.fail("verdict must be a ReceptionVerdict record or null")
        if not isinstance(self.placement, Placement):
            raise check.fail("placement must be a Placement record")

    def to_json(self) -> dict[str, object]:
        """The record as JSON-native values, in the shape it is published."""
        return {
            "station_id": self.station_id,
            "assignment_id": self.assignment_id,
            "observation_id": self.observation_id,
            "revision": self.revision,
            "verdict": None if self.verdict is None else self.verdict.to_json(),
            "placement": self.placement.to_json(),
        }

    @classmethod
    def from_json(cls, stored: object) -> Reception:
        """Read the record back, refusing a field this version does not know."""
        fields = check.fields(stored, _RECEPTION_FIELDS, "reception")
        verdict = fields["verdict"]
        return cls(
            station_id=check.text(fields["station_id"], "station_id"),
            assignment_id=check.text(fields["assignment_id"], "assignment_id"),
            observation_id=check.text(fields["observation_id"], "observation_id"),
            revision=check.integer(fields["revision"], "revision", minimum=1),
            verdict=None if verdict is None else ReceptionVerdict.from_json(verdict),
            placement=Placement.from_json(fields["placement"]),
        )


def _vouches(placement: Placement) -> bool:
    """Whether the evidence meets the coastline check's own bar for consistent."""
    return (
        placement.p95_km is not None
        and placement.p95_km <= CONSISTENT_MAX_P95_KM
        and placement.matched >= CONSISTENT_MIN_MATCHES
        and placement.strips_covered >= CONSISTENT_MIN_STRIPS
    )


def _optional(fields: Mapping[str, object], name: str) -> float | None:
    value = fields[name]
    return None if value is None else check.number(value, name)


_RECEPTION_FIELDS = frozenset(
    {
        "station_id",
        "assignment_id",
        "observation_id",
        "revision",
        "verdict",
        "placement",
    }
)


def _not_one_of(
    value: object, allowed: tuple[str, ...], name: str
) -> check.MalformedImageryError:
    return check.fail(f"{name} {value!r} is not one of {allowed}")
