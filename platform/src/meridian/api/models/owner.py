"""Request and response bodies of the owner surface (D-382)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

__all__ = ["SessionAnswer", "SignIn"]


class SignIn(BaseModel):
    """The sign-in body: the key, and nothing else."""

    model_config = ConfigDict(extra="forbid")
    key: str


class SessionAnswer(BaseModel):
    """Whose page this is, and until when."""

    station_id: str
    expires_at: datetime
