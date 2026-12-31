"""One message of the live stream: which public views to read again (D-410).

It carries no figure, no station and no satellite. ``at`` is a whole minute,
like every time published about a pass (D-093).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from meridian.api.live_feed import Kind

__all__ = ["LiveChange"]


class LiveChange(BaseModel):
    """The views that changed since the reader's last message."""

    kinds: list[Kind]
    """Empty on the first message of a new stream: nothing has changed yet."""

    at: datetime
    """The minute it was sent in, floored from the platform's clock."""
