"""What a station says about itself when it registers: the ``[profile]`` table.

The same TOML file that says how a station runs says what it is (D-127, D-390):
its name, its operator, where it stands, what it can receive and what is in the
way. Only ``meridian-register`` reads this table; the running station ignores it,
because nothing it declares changes after registration except by registering
again.

**Checked here, and again by the platform.** Each value is checked for its type
and range before an invite is spent on it. The platform checks the same body
against MSP §4.1 and refuses it as ``malformed``, but a refusal after the invite
has been sent is a refusal an operator meets only on the station, so the
obvious mistakes are caught on the station first.

**Simulated is declared here and nowhere else a station can edit later.** It is
sent once, at registration, and the credentials keep it (D-125, D-127). A
simulated profile needs its ``simulator_run_id`` and ``seed`` (MSP §5), and a
measured one may not carry either.

Reference: docs/MSP-SPEC.md §4.1, §5; docs/DECISIONS.md D-127, D-175, D-390.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping, Set
from pathlib import Path

from meridian_client.registration import ReceiveChain, StationProfile
from meridian_client.station_config import ConfigError

__all__ = ["BANDS", "POLARISATIONS", "load_station_profile"]

BANDS = frozenset({"vhf", "uhf", "l", "s", "other"})
POLARISATIONS = frozenset({"rhcp", "lhcp", "linear_v", "linear_h", "linear", "none"})

_PROFILE_KEYS = frozenset(
    {
        "name",
        "operator",
        "lat_deg",
        "lon_deg",
        "alt_m",
        "location_precision_decimals",
        "horizon_mask",
        "simulated",
        "simulator_run_id",
        "seed",
        "chains",
    }
)
_CHAIN_KEYS = frozenset(
    {
        "band",
        "freq_min_hz",
        "freq_max_hz",
        "modes",
        "polarisation",
        "tracking",
        "min_elevation_deg",
    }
)


def load_station_profile(path: Path) -> StationProfile:
    """Read and check the ``[profile]`` table of one station's configuration.

    Args:
        path: The station's TOML file, the one ``meridian-station`` runs from.

    Returns:
        The profile to register with.

    Raises:
        ConfigError: The file cannot be read, has no ``[profile]`` table, or a
            value in it is missing, unknown, of the wrong type or out of range.
    """
    try:
        stored = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"{path} could not be read: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path} is not valid TOML: {exc}") from exc
    table = stored.get("profile")
    if not isinstance(table, Mapping):
        message = (
            f"{path} has no [profile] table: a station says what it is before it "
            "registers (docs/OPERATIONS.md § Registering a station)"
        )
        raise ConfigError(message)
    _known(table, _PROFILE_KEYS, "profile")
    chains = table.get("chains")
    if not isinstance(chains, list) or not chains:
        raise ConfigError("profile needs at least one [[profile.chains]] table")
    simulated = table.get("simulated", False)
    if not isinstance(simulated, bool):
        raise ConfigError("profile.simulated must be true or false")
    run_id, seed = _simulation(table, simulated=simulated)
    precision = _integer(table, "location_precision_decimals", default=2)
    if not 1 <= precision <= 6:  # noqa: PLR2004 — MSP §4.1's range
        raise ConfigError("profile.location_precision_decimals must be 1 to 6")
    return StationProfile(
        name=_text(table, "name"),
        operator=_text(table, "operator"),
        lat_deg=_number(table, "lat_deg", low=-90.0, high=90.0),
        lon_deg=_number(table, "lon_deg", low=-180.0, high=180.0),
        alt_m=_number(table, "alt_m", low=-500.0, high=9000.0),
        capabilities=tuple(
            _chain(one, f"profile.chains[{index}]") for index, one in enumerate(chains)
        ),
        location_precision_decimals=precision,
        simulated=simulated,
        simulator_run_id=run_id,
        seed=seed,
        horizon_mask=_mask(table.get("horizon_mask", [])),
    )


def _simulation(
    table: Mapping[str, object], *, simulated: bool
) -> tuple[str | None, int | None]:
    """MSP §5's pair: both with ``simulated = true``, neither without."""
    if not simulated:
        if "simulator_run_id" in table or "seed" in table:
            message = (
                "profile.simulator_run_id and profile.seed belong to a simulated "
                "station only (MSP §5)"
            )
            raise ConfigError(message)
        return None, None
    return _text(table, "simulator_run_id"), _integer(table, "seed", default=None)


def _chain(value: object, where: str) -> ReceiveChain:
    """One ``[[profile.chains]]`` table, as MSP §4.1's capability."""
    if not isinstance(value, Mapping):
        raise ConfigError(f"{where} must be a table")
    _known(value, _CHAIN_KEYS, where)
    band = _text(value, "band", where=where)
    if band not in BANDS:
        raise ConfigError(f"{where}.band must be one of {sorted(BANDS)}")
    polarisation = _text(value, "polarisation", where=where)
    if polarisation not in POLARISATIONS:
        known = sorted(POLARISATIONS)
        raise ConfigError(f"{where}.polarisation must be one of {known}")
    low = _integer(value, "freq_min_hz", default=None, where=where)
    high = _integer(value, "freq_max_hz", default=None, where=where)
    if not 0 < low <= high:
        raise ConfigError(f"{where} needs 0 < freq_min_hz <= freq_max_hz")
    modes = value.get("modes")
    if (
        not isinstance(modes, list)
        or not modes
        or not all(isinstance(one, str) and one for one in modes)
    ):
        raise ConfigError(f"{where}.modes must be a list of mode names, such as lrpt")
    tracking = value.get("tracking", False)
    if not isinstance(tracking, bool):
        raise ConfigError(f"{where}.tracking must be true or false")
    return ReceiveChain(
        band=band,
        freq_min_hz=low,
        freq_max_hz=high,
        modes=tuple(modes),
        polarisation=polarisation,
        tracking=tracking,
        min_elevation_deg=_number(
            value, "min_elevation_deg", low=-90.0, high=90.0, where=where
        ),
    )


def _mask(value: object) -> tuple[tuple[float, float], ...]:
    """``horizon_mask`` as ``[azimuth_deg, min_elevation_deg]`` pairs (D-175)."""
    if not isinstance(value, list):
        raise ConfigError("profile.horizon_mask must be a list of [azimuth, elevation]")
    pairs = []
    for index, one in enumerate(value):
        if not _pair(one):
            message = (
                f"profile.horizon_mask[{index}] must be [azimuth_deg, "
                "min_elevation_deg], azimuth 0 to 360 and elevation -90 to 90"
            )
            raise ConfigError(message)
        pairs.append((float(one[0]), float(one[1])))
    return tuple(pairs)


def _pair(one: object) -> bool:
    if not isinstance(one, list) or len(one) != 2:  # noqa: PLR2004 — a pair
        return False
    if not all(_is_number(part) for part in one):
        return False
    azimuth, elevation = float(one[0]), float(one[1])
    return 0.0 <= azimuth <= 360.0 and -90.0 <= elevation <= 90.0  # noqa: PLR2004


def _known(table: Mapping[str, object], known: Set[str], where: str) -> None:
    unknown = sorted(set(table) - known)
    if unknown:
        raise ConfigError(f"{where}: unknown key {', '.join(unknown)}")


def _text(table: Mapping[str, object], key: str, *, where: str = "profile") -> str:
    value = table.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} must be a non-empty string")
    return value


def _integer(
    table: Mapping[str, object],
    key: str,
    *,
    default: int | None,
    where: str = "profile",
) -> int:
    value = table.get(key, default)
    # bool is a subclass of int, and `true` is not a frequency.
    if not isinstance(value, int) or isinstance(value, bool):
        raise ConfigError(f"{where}.{key} must be a whole number")
    return value


def _number(
    table: Mapping[str, object],
    key: str,
    *,
    low: float,
    high: float,
    where: str = "profile",
) -> float:
    value = table.get(key)
    if not _is_number(value):
        raise ConfigError(f"{where}.{key} must be a number")
    number = float(value)  # type: ignore[arg-type]  # checked just above
    if not low <= number <= high:
        raise ConfigError(f"{where}.{key} must be {low:g} to {high:g}")
    return number


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)
