"""``meridian-register`` against the real platform, over real MSP (D-391).

``tests/unit/test_register_command.py`` walks every state of the station's
directory against a stand-in. This runs the flows that matter against the
registry that has to honour them: a first registration, a second run that sends
nothing, and a rotation through an invite bound to the station that keeps its
``station_id`` (D-034).

Marked ``msp_conformance`` by the directory hook in ``tests/conftest.py``.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from meridian.api.app import create_app
from meridian.api.dependencies import get_connection
from meridian.store.invites import hash_invite_token
from meridian_client import register_station
from meridian_client.credentials import load_credentials

CONFIG = """
[station]
base_url = "http://platform.test"
state_dir = "state"

[receiver]
kind = "simulated"

[profile]
name = "station-cli"
operator = "meridian"
lat_deg = 12.9716
lon_deg = 77.5946
alt_m = 920.0
simulated = true
simulator_run_id = "register-command"
seed = 11

[[profile.chains]]
band = "vhf"
freq_min_hz = 136000000
freq_max_hz = 138000000
modes = ["lrpt"]
polarisation = "rhcp"
tracking = false
min_elevation_deg = 10.0
"""


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    """Undo everything this test writes."""
    with conn.transaction(force_rollback=True):
        yield conn


@pytest.fixture
def http_transport(
    database_url: str, rollback: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[httpx.BaseTransport]:
    """The application in-process, reached through the command's own transport."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TOKEN_HASH_PEPPER", "register-command-pepper")
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: rollback
    with TestClient(app) as started:
        yield started._transport
    app.dependency_overrides.clear()


def issue_invite(rollback: Any, plaintext: str, station_id: str | None = None) -> None:
    """One unconsumed invite, bound to ``station_id`` when it is given."""
    with rollback.cursor() as cur:
        cur.execute(
            "insert into invite_tokens (token_sha256, label, issued_for_station_id)"
            " values (%s, %s, %s)",
            (hash_invite_token(plaintext), "register-command", station_id),
        )


def run(config: Path, transport: httpx.BaseTransport, *extra: str, invite: str) -> int:
    return register_station.main(
        ["--config", str(config), "--invite-file", "-", *extra],
        http_transport=transport,
        stdin=io.StringIO(invite + "\n"),
    )


def test_registers_once_and_rotates_through_a_bound_invite(
    tmp_path: Path, rollback: Any, http_transport: httpx.BaseTransport
) -> None:
    config = tmp_path / "station.toml"
    config.write_text(CONFIG, encoding="utf-8")
    credentials = tmp_path / "state" / "credentials.json"
    issue_invite(rollback, "first-invite")

    assert run(config, http_transport, invite="first-invite") == 0
    first = load_credentials(credentials)
    assert first is not None
    assert first.simulated is True

    assert run(config, http_transport, invite="") == 0, "a second run sends nothing"
    assert load_credentials(credentials) == first

    issue_invite(rollback, "bound-invite", first.station_id)
    assert run(config, http_transport, "--rotate", invite="bound-invite") == 0
    rotated = load_credentials(credentials)
    assert rotated is not None
    assert rotated.station_id == first.station_id
    assert rotated.bearer_token != first.bearer_token
    with rollback.cursor() as cur:
        cur.execute("select count(*) from stations where name = 'station-cli'")
        assert cur.fetchone()[0] == 1, "one station, however many runs"
