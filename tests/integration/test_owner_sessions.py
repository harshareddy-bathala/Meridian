"""Signing in as a station's owner: the cookie, the header, each refusal (D-382)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from meridian.api import platform_clock
from meridian.api.app import create_app
from meridian.api.dependencies import get_connection
from meridian.registry.pepper_rotation import Peppers
from meridian.store.owner_keys import create_owner_key, revoke_owner_key

STATION_ID = "st_0wn3r2"
PEPPER = "owner-session-pepper"
HEADER = {"X-Meridian-Owner": "1"}
SESSION = "/owner/v1/session"


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    with conn.transaction(force_rollback=True):
        with conn.cursor() as cur:
            cur.execute(
                "insert into stations (station_id, name, operator, lat_deg, lon_deg,"
                " alt_m, token_sha256, registration_key_sha256)"
                " values (%s, 'Owned', 'tests', 12.97, 77.59, 920.0, %s, %s)",
                (STATION_ID, b"\x04" * 32, b"\x05" * 32),
            )
        yield conn


@pytest.fixture
def client(
    database_url: str, rollback: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TOKEN_HASH_PEPPER", PEPPER)
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: rollback
    # https: a Secure cookie is never sent over plain http, by the test client
    # any more than by a browser.
    with TestClient(app, base_url="https://testserver") as started:
        yield started
    app.dependency_overrides.clear()


@pytest.fixture
def key(rollback: Any) -> tuple[str, int]:
    plaintext, row = create_owner_key(rollback, Peppers(PEPPER), STATION_ID)
    return plaintext, row.id


def test_a_key_signs_in_with_a_cookie_no_script_or_other_site_can_use(
    client: TestClient, key: tuple[str, int]
) -> None:
    answer = client.post(SESSION, json={"key": key[0]}, headers=HEADER)

    assert answer.status_code == 200
    assert answer.json()["station_id"] == STATION_ID
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("__Host-meridian_owner=")
    for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert part.lower() in cookie.lower()
    assert "domain=" not in cookie.lower()
    assert answer.headers["cache-control"] == "no-store"
    assert client.get(SESSION).json()["station_id"] == STATION_ID


def test_a_sign_in_without_the_owner_header_is_refused(
    client: TestClient, key: tuple[str, int]
) -> None:
    answer = client.post(SESSION, json={"key": key[0]})

    assert answer.status_code == 400
    assert answer.json()["error"] == "bad_request"
    assert "set-cookie" not in answer.headers


def test_a_wrong_key_and_a_revoked_key_are_refused_alike(
    client: TestClient, rollback: Any, key: tuple[str, int]
) -> None:
    wrong = client.post(SESSION, json={"key": "mok_wrong"}, headers=HEADER)
    revoke_owner_key(rollback, key[1])
    revoked = client.post(SESSION, json={"key": key[0]}, headers=HEADER)

    assert wrong.status_code == revoked.status_code == 401
    assert wrong.json() == revoked.json()
    assert revoked.headers["cache-control"] == "no-store"


def test_revoking_the_key_ends_a_session_already_open(
    client: TestClient, rollback: Any, key: tuple[str, int]
) -> None:
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)

    revoke_owner_key(rollback, key[1])

    assert client.get(SESSION).status_code == 401


def test_a_session_ends_when_it_expires(
    client: TestClient, key: tuple[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    later = datetime.now(UTC) + timedelta(hours=12, minutes=1)

    monkeypatch.setattr(platform_clock, "utc_now", lambda: later)

    assert client.get(SESSION).status_code == 401


def test_signing_out_ends_the_session_and_clears_the_cookie(
    client: TestClient, key: tuple[str, int]
) -> None:
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    cookie = client.cookies.get("__Host-meridian_owner")

    refused = client.delete(SESSION)
    out = client.delete(SESSION, headers=HEADER)

    assert refused.status_code == 400, "signing out is a change, and needs the header"
    assert out.status_code == 204
    client.cookies.set("__Host-meridian_owner", cookie or "")
    assert client.get(SESSION).status_code == 401, "the old cookie no longer works"


def test_no_cookie_is_not_signed_in(client: TestClient) -> None:
    answer = client.get(SESSION)

    assert answer.status_code == 401
    assert answer.json()["error"] == "unauthorized"
    assert answer.headers["cache-control"] == "no-store"


def test_an_owner_reads_their_station_at_full_precision_and_only_theirs(
    client: TestClient, rollback: Any, key: tuple[str, int]
) -> None:
    with rollback.cursor() as cur:
        cur.execute(
            "insert into stations (station_id, name, operator, lat_deg, lon_deg,"
            " alt_m, token_sha256, registration_key_sha256,"
            " location_precision_decimals)"
            " values ('st_0th3r9', 'Other', 'tests', 51.501234, -0.141234, 24.0,"
            " %s, %s, 1)",
            (b"\x06" * 32, b"\x07" * 32),
        )
    other_key, _ = create_owner_key(rollback, Peppers(PEPPER), "st_0th3r9")

    assert client.get("/owner/v1/station").status_code == 401
    client.post(SESSION, json={"key": other_key}, headers=HEADER)
    other = client.get("/owner/v1/station")

    assert other.status_code == 200
    assert other.headers["cache-control"] == "no-store"
    body = other.json()
    assert body["station_id"] == "st_0th3r9"
    assert (body["lat_deg"], body["lon_deg"]) == (51.501234, -0.141234)
    assert body["location_precision_decimals"] == 1
    assert body["latest_heartbeat"] is None

    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    assert client.get("/owner/v1/station").json()["station_id"] == STATION_ID


def test_an_owner_sees_their_windows_to_the_second(
    client: TestClient,
    key: tuple[str, int],
    schedule_rows: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2026, 9, 14, 6, 0, tzinfo=UTC)
    monkeypatch.setattr(platform_clock, "utc_now", lambda: now)
    elements = schedule_rows.satellite()
    soon = now + timedelta(minutes=10, seconds=33)
    schedule_rows.assignment(
        "as_own_1", schedule_rows.pass_(STATION_ID, soon, element_set_id=elements)
    )
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)

    (window,) = client.get("/owner/v1/station/assignments").json()

    assert window["assignment_id"] == "as_own_1"
    assert window["start_at"].startswith("2026-09-14T06:10:33")


MAINTENANCE = "/owner/v1/station/maintenance"


def test_an_owner_declares_lists_and_withdraws_a_window(
    client: TestClient, key: tuple[str, int]
) -> None:
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    start = datetime.now(UTC) + timedelta(days=1)
    window = {
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=6)).isoformat(),
    }

    unmarked = client.post(MAINTENANCE, json=window)
    declared = client.post(MAINTENANCE, json=window, headers=HEADER)
    listed = client.get(MAINTENANCE).json()
    withdrawn = client.delete(f"{MAINTENANCE}/{declared.json()['id']}", headers=HEADER)
    again = client.delete(f"{MAINTENANCE}/{declared.json()['id']}", headers=HEADER)

    assert unmarked.status_code == 400
    assert declared.status_code == 201
    assert declared.headers["cache-control"] == "no-store"
    assert [one["id"] for one in listed] == [declared.json()["id"]]
    assert withdrawn.status_code == 204
    assert again.status_code == 404
    assert client.get(MAINTENANCE).json() == []


@pytest.mark.parametrize(
    ("start_in", "length", "words"),
    [
        (timedelta(days=1), timedelta(hours=-1), "end after it starts"),
        (timedelta(days=-2), timedelta(hours=1), "already ended"),
        (timedelta(days=1), timedelta(days=15), "at most 14 days"),
        (timedelta(days=91), timedelta(hours=1), "at most 90 days ahead"),
    ],
)
def test_a_window_out_of_bounds_is_refused_in_words(
    client: TestClient,
    key: tuple[str, int],
    start_in: timedelta,
    length: timedelta,
    words: str,
) -> None:
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    start = datetime.now(UTC) + start_in
    window = {
        "starts_at": start.isoformat(),
        "ends_at": (start + length).isoformat(),
    }

    answer = client.post(MAINTENANCE, json=window, headers=HEADER)

    assert answer.status_code == 400
    assert words in answer.json()["message"]


def test_one_owner_cannot_withdraw_another_stations_window(
    client: TestClient, rollback: Any, key: tuple[str, int]
) -> None:
    with rollback.cursor() as cur:
        cur.execute(
            "insert into stations (station_id, name, operator, lat_deg, lon_deg,"
            " alt_m, token_sha256, registration_key_sha256)"
            " values ('st_n3ighb', 'Neighbour', 'tests', 1.0, 2.0, 3.0, %s, %s)",
            (b"\x08" * 32, b"\x09" * 32),
        )
    neighbour, _ = create_owner_key(rollback, Peppers(PEPPER), "st_n3ighb")
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)
    start = datetime.now(UTC) + timedelta(days=1)
    mine = client.post(
        MAINTENANCE,
        json={
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=2)).isoformat(),
        },
        headers=HEADER,
    ).json()

    client.post(SESSION, json={"key": neighbour}, headers=HEADER)
    refused = client.delete(f"{MAINTENANCE}/{mine['id']}", headers=HEADER)

    assert refused.status_code == 404
    assert client.get(MAINTENANCE).json() == []


def test_an_owner_downloads_their_receptions_marked_and_uncached(
    client: TestClient, key: tuple[str, int], schedule_rows: Any
) -> None:
    from meridian.api.owner.receptions import COLUMNS, spreadsheet_safe

    elements = schedule_rows.satellite()
    aos = datetime(2026, 9, 14, 6, 10, 33, tzinfo=UTC)
    schedule_rows.assignment(
        "as_rx_1", schedule_rows.pass_(STATION_ID, aos, element_set_id=elements)
    )
    schedule_rows.observation("as_rx_1")
    client.post(SESSION, json={"key": key[0]}, headers=HEADER)

    answer = client.get("/owner/v1/station/receptions.csv")

    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/csv")
    assert answer.headers["cache-control"] == "no-store"
    assert "attachment" in answer.headers["content-disposition"]
    header, row = answer.text.strip().split("\n")
    assert header.split(",") == list(COLUMNS)
    assert row.split(",")[1] == "as_rx_1"
    assert row.split(",")[-1] in {"true", "false"}
    assert spreadsheet_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert spreadsheet_safe("lrpt") == "lrpt"


def test_no_public_description_names_the_owner_surface(client: TestClient) -> None:
    """The public API's reference carries no owner route, model or field."""
    described = client.get("/openapi.json").text.lower()

    for word in ("/owner/", "owner_key", "ownerstation", "maintenance_window", "mok_"):
        assert word not in described, word
