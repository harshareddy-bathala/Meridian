"""``meridian-register``: each state of a station's directory has one answer (D-391).

The platform here is ``httpx.MockTransport``, standing in for MSP §4.1's
``register``: it records each body it was sent and answers as the platform's
registry would. The real platform's half of the same flows is
``tests/msp_conformance/test_register_command.py``.
"""

from __future__ import annotations

import errno
import io
import json
import os
import stat
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from meridian_client import register_station
from meridian_client.credentials import (
    StationCredentials,
    load_credentials,
    save_credentials,
)

PROFILE = """
[profile]
name = "station-001"
operator = "meridian"
lat_deg = 12.9716
lon_deg = 77.5946
alt_m = 920.0
{extra}

[[profile.chains]]
band = "vhf"
freq_min_hz = 136000000
freq_max_hz = 138000000
modes = ["lrpt"]
polarisation = "rhcp"
tracking = false
min_elevation_deg = 10.0
"""
SIMULATED = 'simulated = true\nsimulator_run_id = "run-1"\nseed = 7'


class Platform:
    """The register endpoint, answering with ``station_id`` and a fresh token."""

    def __init__(self, station_id: str = "st_7fa3c1") -> None:
        self.station_id = station_id
        self.bodies: list[dict[str, object]] = []
        self.fail_next: Callable[[], httpx.Response] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/msp/v0/register"
        self.bodies.append(json.loads(request.content))
        if self.fail_next is not None:
            failing, self.fail_next = self.fail_next, None
            return failing()
        body = {
            "station_id": self.station_id,
            "token": f"token-{len(self.bodies)}",
            "heartbeat_interval_s": 30,
        }
        return httpx.Response(201, json=body)


def write_config(
    tmp_path: Path, *, kind: str = "simulated", extra: str = SIMULATED
) -> Path:
    path = tmp_path / "station.toml"
    path.write_text(
        f'[station]\nbase_url = "http://platform.test"\nstate_dir = "state"\n\n'
        f'[receiver]\nkind = "{kind}"\n' + PROFILE.format(extra=extra),
        encoding="utf-8",
    )
    return path


def run(
    config: Path,
    platform: Platform,
    *extra: str,
    invite: str = "invite-abc\n",
) -> int:
    return register_station.main(
        ["--config", str(config), "--invite-file", "-", *extra],
        http_transport=httpx.MockTransport(platform),
        stdin=io.StringIO(invite),
    )


def test_a_first_run_registers_and_writes_private_credentials(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    platform = Platform()

    code = run(write_config(tmp_path), platform)

    assert code == 0
    (body,) = platform.bodies
    assert body["invite_token"] == "invite-abc"
    assert body["simulated"] is True
    held = load_credentials(tmp_path / "state" / "credentials.json")
    assert held is not None
    assert held.station_id == "st_7fa3c1"
    assert held.simulated is True
    assert held.registration_key == body["registration_key"]
    mode = (tmp_path / "state" / "credentials.json").stat().st_mode
    assert stat.S_IMODE(mode) == 0o600
    said = capsys.readouterr().out
    assert "registered as st_7fa3c1 (simulated)" in said
    assert "token-1" not in said, "the token is never printed"


def test_a_second_run_sends_nothing_and_needs_no_invite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    run(config, platform)
    before = (tmp_path / "state" / "credentials.json").read_bytes()

    code = run(config, platform, invite="")

    assert code == 0
    assert len(platform.bodies) == 1
    assert (tmp_path / "state" / "credentials.json").read_bytes() == before
    assert "already registered as st_7fa3c1" in capsys.readouterr().out


def test_a_lost_answer_is_retried_with_the_same_key(tmp_path: Path) -> None:
    config = write_config(tmp_path)
    platform = Platform()

    def lost() -> httpx.Response:
        raise httpx.ReadError("the answer was lost")

    platform.fail_next = lost
    code = run(config, platform)

    assert code == 0, "the transport retried, and the platform recognised the key"
    first, second = platform.bodies
    assert first["registration_key"] == second["registration_key"]


def test_a_run_after_a_failed_one_sends_the_key_written_before_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    platform.fail_next = lambda: httpx.Response(
        403, json={"error": "invalid_invite", "message": "no"}
    )
    assert run(config, platform) == 1
    assert "invite was never valid" in capsys.readouterr().err
    assert load_credentials(tmp_path / "state" / "credentials.json") is None

    assert run(config, platform) == 0

    first, second = platform.bodies
    assert first["registration_key"] == second["registration_key"]


def test_a_registered_station_answers_without_its_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    run(config, platform)
    text = config.read_text(encoding="utf-8")
    config.write_text(text[: text.index("[profile]")], encoding="utf-8")

    assert run(config, platform, invite="") == 0

    assert len(platform.bodies) == 1
    assert "already registered as st_7fa3c1" in capsys.readouterr().out


def test_a_key_that_cannot_reach_disk_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing(_descriptor: int) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(os, "fsync", failing)
    platform = Platform()

    assert run(write_config(tmp_path), platform) == 1

    assert platform.bodies == []
    assert "Input/output error" in capsys.readouterr().err


@pytest.mark.parametrize("rotate", [False, True], ids=["first", "restoring"])
def test_a_filesystem_without_hard_links_is_explained_and_sends_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    rotate: bool,
) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    if rotate:
        run(config, platform)
        (tmp_path / "state" / "registration_key").unlink()
    before = list(platform.bodies)

    def hardlink_to(_self: Path, _target: Path) -> None:
        raise NotImplementedError

    monkeypatch.setattr(Path, "hardlink_to", hardlink_to)

    assert run(config, platform, *(["--rotate"] if rotate else [])) == 1

    assert platform.bodies == before
    assert not (tmp_path / "state" / "registration_key").exists()
    assert "without hard links" in capsys.readouterr().err


def test_a_closed_prompt_sends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    def closed(*_args: object, **_kwargs: object) -> str:
        raise EOFError

    monkeypatch.setattr(register_station.getpass, "getpass", closed)
    platform = Platform()

    code = register_station.main(
        ["--config", str(write_config(tmp_path))],
        http_transport=httpx.MockTransport(platform),
        stdin=Terminal(),
    )

    assert code == 1
    assert platform.bodies == []
    assert "no invite was given" in capsys.readouterr().err


def test_unreadable_credentials_stop_it_before_anything_is_sent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "credentials.json").write_text("{", encoding="utf-8")
    platform = Platform()

    assert run(config, platform) == 1

    assert platform.bodies == []
    assert "would make a second station" in capsys.readouterr().err


def test_a_rotation_keeps_the_station_and_its_key(tmp_path: Path) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    run(config, platform)
    key = (tmp_path / "state" / "registration_key").read_text(encoding="utf-8")
    (tmp_path / "state" / "registration_key").unlink()

    code = run(config, platform, "--rotate", invite="bound-invite\n")

    assert code == 0
    rotation = platform.bodies[-1]
    assert rotation["invite_token"] == "bound-invite"
    assert rotation["registration_key"] == key.strip(), "put back from credentials"
    held = load_credentials(tmp_path / "state" / "credentials.json")
    assert held is not None
    assert held.bearer_token == "token-2"


def test_a_rotation_answered_with_another_station_keeps_the_old_credentials(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    platform = Platform()
    run(config, platform)
    before = (tmp_path / "state" / "credentials.json").read_bytes()
    platform.station_id = "st_000new"

    code = run(config, platform, "--rotate", invite="unbound-invite\n")

    assert code == 1
    assert (tmp_path / "state" / "credentials.json").read_bytes() == before
    said = capsys.readouterr().err
    assert "revoke st_000new" in said
    assert "--for-station st_7fa3c1" in said


def test_rotate_without_credentials_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    platform = Platform()

    assert run(write_config(tmp_path), platform, "--rotate") == 1

    assert platform.bodies == []
    assert "run without --rotate" in capsys.readouterr().err


def test_a_rotation_cannot_change_whether_the_station_is_simulated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = write_config(tmp_path)
    save_credentials(
        tmp_path / "state" / "credentials.json",
        StationCredentials("st_7fa3c1", "t", "k", 30, simulated=False),
    )
    platform = Platform()

    assert run(config, platform, "--rotate") == 1

    assert platform.bodies == []
    assert "simulated setting differs" in capsys.readouterr().err


def test_a_receiver_that_does_not_hear_the_sky_registers_only_as_simulated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    platform = Platform()

    assert run(write_config(tmp_path, kind="simulated", extra=""), platform) == 1

    assert platform.bodies == []
    assert "can only register as simulated" in capsys.readouterr().err


def test_an_empty_invite_sends_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    platform = Platform()

    assert run(write_config(tmp_path), platform, invite="\n") == 1

    assert platform.bodies == []
    assert "no invite was given" in capsys.readouterr().err


def test_an_unreachable_platform_says_running_again_is_safe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    code = register_station.main(
        ["--config", str(write_config(tmp_path)), "--invite-file", "-"],
        http_transport=httpx.MockTransport(down),
        stdin=io.StringIO("invite\n"),
    )

    assert code == 1
    assert "Running the same command again is safe" in capsys.readouterr().err
    assert (tmp_path / "state" / "registration_key").is_file(), "written first"


def test_the_invite_is_read_from_a_file(tmp_path: Path) -> None:
    invite = tmp_path / "invite"
    invite.write_text("from-a-file\n", encoding="utf-8")
    platform = Platform()

    code = register_station.main(
        ["--config", str(write_config(tmp_path)), "--invite-file", str(invite)],
        http_transport=httpx.MockTransport(platform),
        stdin=io.StringIO(""),
    )

    assert code == 0
    assert platform.bodies[0]["invite_token"] == "from-a-file"


def test_there_is_no_way_to_pass_the_invite_on_the_command_line() -> None:
    options = {
        option
        for action in register_station.build_parser()._actions
        for option in action.option_strings
    }

    assert not any("invite" in one and one != "--invite-file" for one in options)
