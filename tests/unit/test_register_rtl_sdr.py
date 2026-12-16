"""``meridian-register`` with the physical receiver: measured only (D-125, D-390).

The commissioning example ``deploy/station/station.toml.example`` names an
``rtl_sdr`` receiver, which hears the sky, so its ``[profile]`` must register a
measured station, and the same receiver with a simulated profile is refused
before the invite is spent.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pytest

from meridian_client import register_station
from meridian_client.credentials import load_credentials

EXAMPLE = Path(__file__).resolve().parents[2] / "deploy/station/station.toml.example"


class Platform:
    """The register endpoint: records each body and answers with a token."""

    def __init__(self) -> None:
        self.bodies: list[dict[str, object]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        body = {"station_id": "st_7fa3c1", "token": "t", "heartbeat_interval_s": 30}
        return httpx.Response(201, json=body)


def local_copy(tmp_path: Path, *, append: str = "") -> Path:
    """The example, pointed at a test platform and a temporary state directory."""
    text = EXAMPLE.read_text(encoding="utf-8")
    text = text.replace('"https://platform.example"', '"http://platform.test"')
    text = text.replace('"/var/lib/meridian-station"', f'"{tmp_path / "state"}"')
    text = text.replace("[[profile.chains]]", append + "\n[[profile.chains]]", 1)
    path = tmp_path / "station.toml"
    path.write_text(text, encoding="utf-8")
    return path


def run(config: Path, platform: Platform) -> int:
    return register_station.main(
        ["--config", str(config), "--invite-file", "-"],
        http_transport=httpx.MockTransport(platform),
        stdin=io.StringIO("invite-abc\n"),
    )


def test_the_commissioning_example_registers_a_measured_station(
    tmp_path: Path,
) -> None:
    platform = Platform()

    assert run(local_copy(tmp_path), platform) == 0

    (body,) = platform.bodies
    assert body["simulated"] is False
    credentials = load_credentials(tmp_path / "state" / "credentials.json")
    assert credentials.station_id == "st_7fa3c1"


def test_an_rtl_sdr_station_is_refused_a_simulated_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    platform = Platform()
    simulated = 'simulated = true\nsimulator_run_id = "run-1"\nseed = 7\n'

    assert run(local_copy(tmp_path, append=simulated), platform) == 1

    assert platform.bodies == []
    assert "'rtl_sdr' hears the sky" in capsys.readouterr().err
