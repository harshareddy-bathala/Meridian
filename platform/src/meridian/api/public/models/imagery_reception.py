"""What a received scene's manifest says about its reception (D-406).

A scene one of Meridian's own stations received states the station, the pass
it was given and the revision of its observation, the reception verdict as
stored or null, and how the picture was placed: the coastline check's verdict
with the evidence for it. Kept beside ``imagery.py``, which serves it.

``consistent`` is held to the coastline check's own bar here as in ingest
(``meridian_ingest.imagery.model_reception``), so no reader accepts a placement
the check would have called unverified. ``test_imagery_endpoint_models.py``
holds the two sides equal.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "CONSISTENT_MAX_P95_KM",
    "CONSISTENT_MIN_MATCHES",
    "CONSISTENT_MIN_STRIPS",
    "RECEIVED_TEMPLATES",
    "ReceptionVerdict",
    "ScenePlacement",
    "SceneReception",
]

CONSISTENT_MIN_MATCHES = 20
CONSISTENT_MIN_STRIPS = 3
CONSISTENT_MAX_P95_KM = 10.0
"""The coastline check's bar for ``consistent``, which no reader lowers."""
RECEIVED_TEMPLATES = {
    "imagery-caption-received-1": (
        "a5161db6d79f288ef1ace2acf15db2a267e7eda212d82d5e2efd3bb377e253c4"
    ),
}
"""The received caption templates and their fingerprints, as ingest pins them."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ReceptionVerdict(_Strict):
    """The reception verdict as stored for the observation's revision (D-260)."""

    probability_usable: float = Field(ge=0.0, le=1.0)
    route: Literal["full", "snr", "outcome"]
    method: str = Field(min_length=1, max_length=60)


class ScenePlacement(_Strict):
    """How a received picture was placed, and what the coastline check found.

    ``consistent`` or ``unverified``, never a claim of measured accuracy; the
    decoder's own placement is ``decoder_p95_km``, null until exported (D-394).
    """

    verdict: Literal["consistent", "unverified"]
    reason: str = Field(min_length=1, max_length=200)
    matched: int = Field(ge=0)
    unmatched: int = Field(ge=0)
    median_km: float | None = Field(ge=0.0)
    p95_km: float | None = Field(ge=0.0)
    strips_covered: int = Field(ge=0)
    decoder_p95_km: float | None = Field(ge=0.0)
    line_times: Literal["decoder"]
    element_set_epoch: datetime

    @model_validator(mode="after")
    def _measured(self) -> Self:
        if (self.median_km is None) != (self.p95_km is None):
            raise ValueError("median_km and p95_km are both measured or both null")
        if self.verdict == "consistent" and not (
            self.p95_km is not None
            and self.p95_km <= CONSISTENT_MAX_P95_KM
            and self.matched >= CONSISTENT_MIN_MATCHES
            and self.strips_covered >= CONSISTENT_MIN_STRIPS
        ):
            raise ValueError("a consistent placement states what it measured")
        return self


class SceneReception(_Strict):
    """The reception a received scene came from (D-406)."""

    station_id: str = Field(min_length=1, max_length=60)
    assignment_id: str = Field(min_length=1, max_length=200)
    """The pass the station was given, the same for every revision of it."""
    observation_id: str = Field(pattern=r"^ob_[0-9a-f]{12}$")
    """This revision's public id, as ``/api/v1/observations`` lists it (D-027)."""
    revision: int = Field(ge=1)
    verdict: ReceptionVerdict | None
    placement: ScenePlacement

    @model_validator(mode="after")
    def _one_revision(self) -> Self:
        """The id is migration 0005's ``observation_id()`` of this revision."""
        key = f"{self.assignment_id}:{self.revision}".encode()
        if self.observation_id != f"ob_{hashlib.sha256(key).hexdigest()[:12]}":
            raise ValueError("observation_id is not this assignment's revision")
        return self
