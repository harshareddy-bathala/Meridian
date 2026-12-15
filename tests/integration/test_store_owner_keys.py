"""Owner keys in the database: hashed, bound to a station, revocable (D-381)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from meridian.registry.pepper_rotation import Peppers
from meridian.store.owner_keys import (
    KEY_PREFIX,
    create_owner_key,
    find_live_owner_key,
    list_owner_keys,
    revoke_owner_key,
)

STATION_ID = "st_0wn3r1"
PEPPERS = Peppers("owner-pepper-now")


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    with conn.transaction(force_rollback=True):
        with conn.cursor() as cur:
            cur.execute(
                "insert into stations (station_id, name, operator, lat_deg, lon_deg,"
                " alt_m, token_sha256, registration_key_sha256)"
                " values (%s, 'Owned', 'tests', 12.97, 77.59, 920.0, %s, %s)",
                (STATION_ID, b"\x01" * 32, b"\x02" * 32),
            )
        yield conn


def test_a_key_is_printed_once_and_stored_only_as_its_peppered_hash(
    rollback: Any,
) -> None:
    plaintext, key = create_owner_key(rollback, PEPPERS, STATION_ID)

    assert plaintext.startswith(KEY_PREFIX)
    with rollback.cursor() as cur:
        cur.execute("select key_sha256 from owner_keys where id = %s", (key.id,))
        (stored,) = cur.fetchone()
    assert bytes(stored) == PEPPERS.hash(plaintext)
    assert bytes(stored) != hashlib.sha256(plaintext.encode()).digest()
    assert find_live_owner_key(rollback, PEPPERS, plaintext) == key


def test_a_key_for_no_station_is_refused(rollback: Any) -> None:
    with pytest.raises(LookupError, match="no station"):
        create_owner_key(rollback, PEPPERS, "st_nobody")


def test_a_guess_or_a_station_token_finds_no_key(rollback: Any) -> None:
    create_owner_key(rollback, PEPPERS, STATION_ID)

    assert find_live_owner_key(rollback, PEPPERS, KEY_PREFIX + "guess") is None
    assert find_live_owner_key(rollback, PEPPERS, "no-prefix-at-all") is None


def test_revoking_a_key_ends_its_sessions_and_it_no_longer_signs_in(
    rollback: Any,
) -> None:
    plaintext, key = create_owner_key(rollback, PEPPERS, STATION_ID)
    now = datetime.now(UTC)
    with rollback.cursor() as cur:
        cur.execute(
            "insert into owner_sessions (session_sha256, owner_key_id, expires_at)"
            " values (%s, %s, %s)",
            (b"\x03" * 32, key.id, now + timedelta(hours=1)),
        )

    assert revoke_owner_key(rollback, key.id) is True
    assert revoke_owner_key(rollback, key.id) is False, "revoked once"

    assert find_live_owner_key(rollback, PEPPERS, plaintext) is None
    with rollback.cursor() as cur:
        cur.execute(
            "select ended_at from owner_sessions where owner_key_id = %s", (key.id,)
        )
        (ended,) = cur.fetchone()
    assert ended is not None
    (listed,) = list_owner_keys(rollback, STATION_ID)
    assert listed.revoked_at is not None


def test_a_key_hashed_under_the_previous_pepper_is_rehashed_on_use(
    rollback: Any,
) -> None:
    plaintext, key = create_owner_key(rollback, Peppers("owner-pepper-old"), STATION_ID)
    rotating = Peppers("owner-pepper-now", previous="owner-pepper-old")

    assert find_live_owner_key(rollback, rotating, plaintext) == key
    assert find_live_owner_key(rollback, PEPPERS, plaintext) == key, "now current"


def test_a_maintenance_window_longer_than_a_fortnight_is_refused(
    rollback: Any,
) -> None:
    _, key = create_owner_key(rollback, PEPPERS, STATION_ID)
    start = datetime(2027, 1, 4, tzinfo=UTC)
    psycopg = pytest.importorskip("psycopg")

    with pytest.raises(psycopg.errors.CheckViolation), rollback.transaction():
        rollback.execute(
            "insert into maintenance_windows"
            " (station_id, starts_at, ends_at, declared_by_key_id)"
            " values (%s, %s, %s, %s)",
            (STATION_ID, start, start + timedelta(days=15), key.id),
        )
