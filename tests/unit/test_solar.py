"""The subsolar point, against published instants rather than against itself.

The equinoxes and solstices are the United States Naval Observatory's published
times. The equation of time at its yearly extremes is the textbook figure: the
Sun crosses Greenwich about 16 min 25 s early in early November and 14 min 15 s
late in mid February.

Reference: docs/DECISIONS.md D-411.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from meridian.orbit.solar import subsolar_point


@pytest.mark.parametrize(
    ("at", "lat_deg"),
    [
        (datetime(2024, 3, 20, 3, 6, tzinfo=UTC), 0.0),
        (datetime(2024, 9, 22, 12, 44, tzinfo=UTC), 0.0),
        (datetime(2024, 6, 20, 20, 51, tzinfo=UTC), 23.44),
        (datetime(2024, 12, 21, 9, 20, tzinfo=UTC), -23.44),
    ],
)
def test_the_latitude_at_the_published_equinoxes_and_solstices(
    at: datetime, lat_deg: float
) -> None:
    assert subsolar_point(at).lat_deg == pytest.approx(lat_deg, abs=0.02)


@pytest.mark.parametrize(
    ("day", "sun_ahead_s"),
    [
        (datetime(2026, 11, 3, 12, tzinfo=UTC), 985),
        (datetime(2026, 2, 11, 12, tzinfo=UTC), -855),
    ],
)
def test_the_longitude_carries_the_equation_of_time(
    day: datetime, sun_ahead_s: float
) -> None:
    """At noon UTC an early Sun is already west of Greenwich, by 15° an hour."""
    assert subsolar_point(day).lon_deg == pytest.approx(-sun_ahead_s / 240, abs=0.05)


def test_the_sun_goes_west_once_round_in_a_day() -> None:
    start = datetime(2026, 12, 31, 12, tzinfo=UTC)
    six_later = subsolar_point(start + timedelta(hours=6))

    assert six_later.lon_deg == pytest.approx(
        subsolar_point(start).lon_deg - 90.0, abs=0.05
    )
    for hour in range(24):
        assert -180.0 <= subsolar_point(start + timedelta(hours=hour)).lon_deg < 180.0


def test_a_time_that_is_not_utc_is_refused() -> None:
    with pytest.raises(ValueError, match="at"):
        subsolar_point(datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=5))))
