"""The station host's service unit and driver blacklist, read as text."""

from __future__ import annotations

from pathlib import Path

STATION = Path(__file__).resolve().parents[2] / "deploy" / "station"


def _directives() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for line in (STATION / "meridian-station.service").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            found.setdefault(key.strip(), []).append(value.strip())
    return found


def test_the_unit_waits_for_the_clock_before_any_pass() -> None:
    directives = _directives()

    assert "time-sync.target" in " ".join(directives["After"]).split()
    assert "time-sync.target" in " ".join(directives["Wants"]).split()


def test_the_unit_reaches_the_dongle_and_holds_no_capability() -> None:
    directives = _directives()

    assert directives["SupplementaryGroups"] == ["plugdev"]
    assert directives["CapabilityBoundingSet"] == [""]
    assert directives["NoNewPrivileges"] == ["yes"]


def test_the_dvb_driver_is_kept_off_the_dongle() -> None:
    lines = (STATION / "blacklist-rtlsdr.conf").read_text().splitlines()

    assert "blacklist dvb_usb_rtl28xxu" in lines
