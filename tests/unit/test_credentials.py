"""``meridian_client.credentials`` against a real temporary directory.

Files, not mocks. Everything this module is for happens at the filesystem
boundary — an interrupted write, a mode that is too permissive, a file that is
not there yet — and a mocked ``open`` proves none of it.

Marked as a unit test by living in ``tests/unit``: a temporary directory is not
infrastructure, and nothing here reaches a network or a database.

Reference: docs/DECISIONS.md D-023, D-034.
"""

from __future__ import annotations

import errno
import json
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from meridian_client.credentials import (
    REGISTRATION_KEY_BYTES,
    NoHardLinksError,
    StationCredentials,
    ensure_registration_key,
    load_credentials,
    restore_registration_key,
    save_credentials,
)

REGISTERED = StationCredentials(
    station_id="st_7fa3c1",
    bearer_token="a-bearer-token",
    registration_key="a-registration-key",
    heartbeat_interval_s=30,
)


def test_a_key_is_generated_on_first_call_and_reused_afterwards(
    tmp_path: Path,
) -> None:
    """The property D-023 rests on: the key is stable across restarts.

    A station that generated a fresh key on every boot could never recover a lost
    registration, because the platform stores the hash of the first one.
    """
    path = tmp_path / "registration_key"

    first = ensure_registration_key(path)
    second = ensure_registration_key(path)

    assert first == second
    assert path.read_text(encoding="utf-8").strip() == first


def test_two_stations_do_not_generate_the_same_key(tmp_path: Path) -> None:
    """The key is the only thing separating a retry from a different station.

    Base64 of 32 random bytes is about 43 characters, and the length is asserted
    because a key that silently became short would still round-trip, still pass
    every other test here, and quietly weaken the one proof D-023 rests on.
    """
    first = ensure_registration_key(tmp_path / "one" / "registration_key")
    second = ensure_registration_key(tmp_path / "two" / "registration_key")

    assert first != second
    minimum_length = REGISTRATION_KEY_BYTES  # base64 is longer than the raw bytes
    assert len(first) > minimum_length


def test_the_key_reaches_disk_before_it_is_returned(tmp_path: Path) -> None:
    """The ordering D-023 exists for, asserted rather than assumed.

    If the caller crashes between receiving this key and sending the register
    request, the retry has to present the same key. That only works if the write
    happened first — so the file must already be readable by the time the value
    is in the caller's hands.
    """
    path = tmp_path / "nested" / "registration_key"

    key = ensure_registration_key(path)

    assert path.exists()
    assert path.read_text(encoding="utf-8").strip() == key


def test_credentials_round_trip(tmp_path: Path) -> None:
    """What a station wrote before a reboot is what it reads after one."""
    path = tmp_path / "credentials.json"

    save_credentials(path, REGISTERED)

    assert load_credentials(path) == REGISTERED


def test_the_heartbeat_interval_survives_a_restart(tmp_path: Path) -> None:
    """MSP §4.2's response does not repeat the interval — only §4.1 states it.

    A station that dropped it would come back knowing who it is and not how often
    to say so.
    """
    path = tmp_path / "credentials.json"
    save_credentials(path, REGISTERED)

    reloaded = load_credentials(path)

    assert reloaded is not None
    assert reloaded.heartbeat_interval_s == 30


def test_an_unregistered_station_reads_none_rather_than_raising(
    tmp_path: Path,
) -> None:
    """First boot is the normal path through `load_credentials`, not a failure."""
    assert load_credentials(tmp_path / "never-written.json") is None


def test_a_corrupt_file_raises_instead_of_reading_as_unregistered(
    tmp_path: Path,
) -> None:
    """Absent and corrupt mean opposite things.

    Absent is a station that should register. Corrupt is a station that must not:
    registering again consumes a second invite and creates a duplicate row for
    one physical installation.
    """
    path = tmp_path / "credentials.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(ValueError, match="not a readable credential file"):
        load_credentials(path)


def test_a_file_missing_a_field_is_corrupt_rather_than_partly_loaded(
    tmp_path: Path,
) -> None:
    """A credential set with no token is not credentials."""
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"station_id": "st_7fa3c1"}), encoding="utf-8")

    with pytest.raises(ValueError, match="not a readable credential file"):
        load_credentials(path)


def test_replacing_credentials_leaves_no_partial_file_behind(tmp_path: Path) -> None:
    """The temporary file is moved into place, not left beside the real one.

    A leftover `.partial` holding a superseded bearer token is a second copy of a
    secret that nothing will ever clean up.
    """
    path = tmp_path / "credentials.json"
    save_credentials(path, REGISTERED)

    rotated = StationCredentials(
        station_id=REGISTERED.station_id,
        bearer_token="a-rotated-token",
        registration_key=REGISTERED.registration_key,
        heartbeat_interval_s=30,
    )
    save_credentials(path, rotated)

    assert [one.name for one in sorted(tmp_path.iterdir())] == ["credentials.json"]
    reloaded = load_credentials(path)
    assert reloaded is not None and reloaded.bearer_token == "a-rotated-token"


@pytest.mark.skipif(os.name == "nt", reason="Windows honours only the read-only bit")
def test_secret_files_are_not_readable_by_other_users(tmp_path: Path) -> None:
    """A bearer token on a shared Pi is a credential other services can read."""
    credentials_path = tmp_path / "credentials.json"
    key_path = tmp_path / "registration_key"
    save_credentials(credentials_path, REGISTERED)
    ensure_registration_key(key_path)

    for path in (credentials_path, key_path):
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode & (stat.S_IRGRP | stat.S_IROTH | stat.S_IWGRP | stat.S_IWOTH) == 0


def test_whether_a_station_is_simulated_survives_a_restart(tmp_path: Path) -> None:
    """D-127: the flag that decides what may report comes from registration.

    A station that forgot it between reboots would be free to pair a simulated
    receiver with a measured station's identity, which is the case D-125 refuses.
    """
    path = tmp_path / "credentials.json"
    save_credentials(path, replace(REGISTERED, simulated=True))

    reloaded = load_credentials(path)

    assert reloaded is not None
    assert reloaded.simulated is True
    assert json.loads(path.read_text(encoding="utf-8"))["simulated"] is True


def test_a_credential_file_written_before_the_flag_existed_reads_as_measured(
    tmp_path: Path,
) -> None:
    """Fail closed: a station whose provenance is not on file gets no synthetic
    receiver, rather than one nobody recorded a reason for."""
    path = tmp_path / "credentials.json"
    path.write_text(
        json.dumps(
            {
                "station_id": "st_7fa3c1",
                "bearer_token": "a-token",
                "registration_key": "a-key",
                "heartbeat_interval_s": 30,
            }
        ),
        encoding="utf-8",
    )

    reloaded = load_credentials(path)

    assert reloaded is not None
    assert reloaded.simulated is False


def test_concurrent_first_registration_keeps_the_first_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process finishes registration key creation while ours draws entropy."""
    path = tmp_path / "registration_key"

    def competing_creation(_size: int) -> str:
        path.write_text("winning-key", encoding="utf-8")
        return "late-key"

    monkeypatch.setattr(
        "meridian_client.credentials.secrets.token_urlsafe", competing_creation
    )
    assert ensure_registration_key(path) == "winning-key"
    assert path.read_text() == "winning-key"
    assert list(tmp_path.iterdir()) == [path]


def test_a_key_kept_in_the_credentials_is_put_back_once(tmp_path: Path) -> None:
    path = tmp_path / "registration_key"

    restore_registration_key(path, "the-old-key")
    restore_registration_key(path, "the-old-key")

    assert path.read_text(encoding="utf-8") == "the-old-key"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert list(tmp_path.iterdir()) == [path]


def test_a_different_key_already_there_is_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "registration_key"
    path.write_text("another-key", encoding="utf-8")

    with pytest.raises(ValueError, match="different registration key"):
        restore_registration_key(path, "the-old-key")

    assert path.read_text(encoding="utf-8") == "another-key"


def test_the_key_is_synced_before_it_has_a_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-023: a power cut after the request must not leave an empty key behind."""
    path = tmp_path / "registration_key"
    events: list[str] = []
    real_fsync, real_link = os.fsync, Path.hardlink_to

    def fsync(descriptor: int) -> None:
        events.append("fsync")
        real_fsync(descriptor)

    def hardlink_to(self: Path, target: Path) -> None:
        events.append("link")
        real_link(self, target)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(Path, "hardlink_to", hardlink_to)
    ensure_registration_key(path)

    assert events[:2] == ["fsync", "link"], "the data first, then its name"
    if os.name == "posix":
        assert events[2:] == ["fsync"], "then the directory holding the name"


def test_a_key_that_cannot_be_synced_is_never_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(_descriptor: int) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(os, "fsync", failing)
    with pytest.raises(OSError, match="Input/output"):
        ensure_registration_key(tmp_path / "registration_key")

    assert list(tmp_path.iterdir()) == []


def test_credentials_that_cannot_be_synced_leave_the_old_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "credentials.json"
    save_credentials(path, REGISTERED)
    before = path.read_bytes()

    def failing(_descriptor: int) -> None:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(os, "fsync", failing)
    with pytest.raises(OSError, match="Input/output"):
        save_credentials(path, replace(REGISTERED, bearer_token="a-new-token"))

    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    "refusal",
    [NotImplementedError(), OSError(errno.EPERM, "Operation not permitted")],
    ids=["no-os-link", "eperm"],
)
@pytest.mark.parametrize("publish", ["first key", "restored key"])
def test_a_filesystem_without_hard_links_is_named_and_overwrites_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    refusal: BaseException,
    publish: str,
) -> None:
    path = tmp_path / "registration_key"

    def hardlink_to(_self: Path, _target: Path) -> None:
        raise refusal

    monkeypatch.setattr(Path, "hardlink_to", hardlink_to)
    with pytest.raises(NoHardLinksError, match="without hard links"):
        if publish == "first key":
            ensure_registration_key(path)
        else:
            restore_registration_key(path, "the-old-key")

    assert list(tmp_path.iterdir()) == []


def test_another_link_failure_is_not_mistaken_for_the_filesystem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def hardlink_to(_self: Path, _target: Path) -> None:
        raise OSError(errno.EROFS, "Read-only file system")

    monkeypatch.setattr(Path, "hardlink_to", hardlink_to)
    with pytest.raises(OSError, match="Read-only") as raised:
        ensure_registration_key(tmp_path / "registration_key")

    assert not isinstance(raised.value, NoHardLinksError)
