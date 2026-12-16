"""The ``[profile]`` table a station registers with (D-390).

Each mistake is caught on the station, before an invite is spent on it, and the
body the profile builds is the one the platform's own model accepts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from meridian_client.registration import build_register_body
from meridian_client.station_config import ConfigError, load_station_config
from meridian_client.station_profile import load_station_profile

CHAIN = """
[[profile.chains]]
band = "vhf"
freq_min_hz = 136000000
freq_max_hz = 138000000
modes = ["lrpt"]
polarisation = "rhcp"
tracking = false
min_elevation_deg = 10.0
"""


def write(tmp_path: Path, profile: str, chain: str = CHAIN) -> Path:
    path = tmp_path / "station.toml"
    path.write_text(
        '[station]\nstate_dir = "state"\n\n[profile]\n' + profile + "\n" + chain,
        encoding="utf-8",
    )
    return path


BASE = """name = "station-001"
operator = "meridian"
lat_deg = 12.9716
lon_deg = 77.5946
alt_m = 920.0
"""


def test_a_measured_station_is_read_whole(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        BASE
        + "location_precision_decimals = 3\n"
        + "horizon_mask = [[0.0, 5.0], [90, 12.5]]\n",
    )

    profile = load_station_profile(path)

    assert profile.name == "station-001"
    assert profile.alt_m == 920.0
    assert profile.location_precision_decimals == 3
    assert profile.horizon_mask == ((0.0, 5.0), (90.0, 12.5))
    assert profile.simulated is False
    (chain,) = profile.capabilities
    assert chain.modes == ("lrpt",)
    assert chain.freq_min_hz == 136_000_000


def test_the_station_still_runs_from_a_file_that_holds_its_profile(
    tmp_path: Path,
) -> None:
    config = load_station_config(write(tmp_path, BASE))

    assert config.paths.state_dir == tmp_path / "state"


def test_the_platform_accepts_the_body_a_profile_builds(tmp_path: Path) -> None:
    registration = pytest.importorskip("meridian.api.models.registration")
    path = write(tmp_path, BASE + "horizon_mask = [[180.0, 8.0]]\n")

    body = build_register_body(load_station_profile(path), "invite", "key")

    parsed = registration.RegisterRequestBody.model_validate(body)
    assert parsed.capabilities[0].horizon_mask[0].min_elevation_deg == 8.0


def test_a_simulated_station_names_its_run_and_seed(tmp_path: Path) -> None:
    path = write(tmp_path, BASE + 'simulated = true\nsimulator_run_id = "r"\nseed = 3')

    profile = load_station_profile(path)

    assert (profile.simulated, profile.simulator_run_id, profile.seed) == (
        True,
        "r",
        3,
    )


@pytest.mark.parametrize(
    ("profile", "chain", "says"),
    [
        ("", CHAIN, "profile.name must be a non-empty string"),
        (BASE + "lat_deg = 91.0\n", CHAIN, None),
        (BASE.replace("12.9716", "91.0"), CHAIN, "lat_deg must be -90 to 90"),
        (BASE.replace("920.0", "true"), CHAIN, "alt_m must be a number"),
        (BASE + "colour = 1\n", CHAIN, "unknown key colour"),
        (BASE, "", "at least one [[profile.chains]]"),
        (BASE, CHAIN.replace('"vhf"', '"hf"'), "band must be one of"),
        (BASE, CHAIN.replace('"rhcp"', '"circular"'), "polarisation must be one of"),
        (BASE, CHAIN.replace("138000000", "1"), "freq_min_hz <= freq_max_hz"),
        (BASE, CHAIN.replace("136000000", "true"), "freq_min_hz must be a whole"),
        (BASE, CHAIN.replace('["lrpt"]', "[]"), "modes must be a list"),
        (BASE, CHAIN.replace("tracking = false", 'tracking = "no"'), "tracking"),
        (BASE, CHAIN + "gain = 3\n", "unknown key gain"),
        (BASE + "location_precision_decimals = 7\n", CHAIN, "1 to 6"),
        (BASE + "horizon_mask = [[400.0, 5.0]]\n", CHAIN, "horizon_mask[0]"),
        (BASE + "horizon_mask = [[10.0]]\n", CHAIN, "horizon_mask[0]"),
        (BASE + "simulated = true\n", CHAIN, "simulator_run_id must be"),
        (BASE + "seed = 3\n", CHAIN, "belong to a simulated station only"),
        (BASE + 'simulated = "yes"\n', CHAIN, "simulated must be true or false"),
    ],
)
def test_each_mistake_is_named_before_an_invite_is_spent(
    tmp_path: Path, profile: str, chain: str, says: str | None
) -> None:
    path = write(tmp_path, profile, chain)

    with pytest.raises(ConfigError) as err:
        load_station_profile(path)

    if says is not None:
        assert says in str(err.value)


def test_a_file_without_a_profile_says_where_to_read(tmp_path: Path) -> None:
    path = tmp_path / "station.toml"
    path.write_text('[station]\nstate_dir = "state"\n', encoding="utf-8")

    with pytest.raises(ConfigError, match="Registering a station"):
        load_station_profile(path)
