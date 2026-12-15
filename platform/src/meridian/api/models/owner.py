"""Request and response bodies of the owner surface (D-382)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

__all__ = [
    "DeclareWindow",
    "OwnerAssignment",
    "OwnerHeartbeat",
    "OwnerLoss",
    "OwnerReport",
    "OwnerStation",
    "OwnerWindow",
    "SessionAnswer",
    "SignIn",
]


class SignIn(BaseModel):
    """The sign-in body: the key, and nothing else."""

    model_config = ConfigDict(extra="forbid")
    key: str


class SessionAnswer(BaseModel):
    """Whose page this is, and until when."""

    station_id: str
    expires_at: datetime


class OwnerHeartbeat(BaseModel):
    """The client's last word: what it was doing and how well its clock agreed."""

    sent_at: datetime
    received_at: datetime
    state: str
    held_assignments: list[str]
    listening_assignment_id: str | None
    listening_satellite_id: str | None
    listening_freq_hz: int | None
    listening_mode: str | None
    clock_offset_s: float | None
    clock_uncertainty_s: float | None


class OwnerStation(BaseModel):
    """The owner's own station, at the precision it registered with, not published."""

    station_id: str
    name: str
    operator: str
    lat_deg: float
    lon_deg: float
    alt_m: float
    location_precision_decimals: int
    """What the public pages round this station's position to (D-082)."""
    simulated: bool
    registered_at: datetime
    last_heartbeat_at: datetime | None
    latest_heartbeat: OwnerHeartbeat | None


class OwnerAssignment(BaseModel):
    """One scheduling decision for the owner's station, with its exact window."""

    assignment_id: str
    satellite_id: str
    start_at: datetime
    end_at: datetime
    centre_freq_hz: int
    mode: str
    timing_uncertainty_s: float
    predicted_yield: float | None
    decision: str
    reason: str
    state: str
    simulated: bool


class DeclareWindow(BaseModel):
    """A window an owner declares: when the station will be away."""

    model_config = ConfigDict(extra="forbid")
    starts_at: datetime
    ends_at: datetime


class OwnerWindow(BaseModel):
    """A declared window, standing or withdrawn."""

    id: int
    starts_at: datetime
    ends_at: datetime
    declared_at: datetime
    withdrawn_at: datetime | None


class OwnerReport(BaseModel):
    """One report written for the station, in the words it was sent with."""

    id: int
    kind: str
    queued_at: datetime
    state: str
    simulated: bool
    subject: str | None
    body: str | None
    """``None`` when what it was written from is no longer stored."""


class OwnerLoss(BaseModel):
    """A lost pass of the owner's station, diagnosed, with every finding as stored."""

    diagnosis_id: int
    assignment_id: str
    satellite_id: str
    window_start: datetime
    window_end: datetime
    classification: str
    cause: str
    tested: list[dict[str, object]]
    """Every cause tested and what it found, unrounded: the public list rounds
    and filters these (D-331); the owner sees what ``meridian diagnosis
    explain`` prints."""
    method: str
    computed_at: datetime
    simulated: bool
