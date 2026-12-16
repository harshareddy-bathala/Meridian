"""``PUT /msp/v0/products/{sha256}`` on the wire, asserted against the specification.

MSP §4.5 (0.4): a station sends the raw bytes of a product it declared in one of
its own observations. These pin the acknowledgement, its two statuses, and every
refusal, each of which must leave nothing stored: a wrong hash, a body of the
wrong size, a product another station declared, and no credential.

The stations are registered through ``POST /msp/v0/register`` and declare their
products through ``POST /msp/v0/observations``, so every row read here is one
the platform wrote itself.

Marked ``msp_conformance`` by the directory hook in ``tests/conftest.py``.

Reference: docs/MSP-SPEC.md §4.5, §6; docs/DECISIONS.md D-176, D-392.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from meridian.api.app import create_app
from meridian.api.dependencies import get_connection, get_connection_lease
from meridian.store.invites import hash_invite_token
from meridian_client.observation_queue import ObservationQueue
from meridian_client.observation_submission import submit_pending
from meridian_client.product_uploads import UploadQueue, upload_next
from meridian_client.reception.product_store import HeldProduct, ProductStore
from meridian_client.transport import MspTransport

CURRENT = {"MSP-Version": "0.4"}
SATELLITE_ID = "norad:57166"
LINE1 = "1 25544U 98067A   26226.50000000  .00001234  00000-0  12345-4 0  9991"
LINE2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.50377579123456"

IMAGE = b"\x89PNG not really, but bytes all the same" * 512
IMAGE_SHA = hashlib.sha256(IMAGE).hexdigest()


def recent(**offset: float) -> datetime:
    return datetime.now(UTC) - timedelta(hours=1) + timedelta(**offset)


def stamp(at: datetime) -> str:
    return at.isoformat().replace("+00:00", "Z")


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    with conn.transaction(force_rollback=True):
        yield conn


@pytest.fixture
def products_dir(tmp_path: Path) -> Path:
    return tmp_path / "products"


@pytest.fixture
def client(
    database_url: str,
    rollback: Any,
    products_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """A client whose writes are rolled back, keeping products under tmp_path."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TOKEN_HASH_PEPPER", "products-conformance-pepper")
    monkeypatch.setenv("PRODUCTS_DIR", str(products_dir))
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: rollback
    app.dependency_overrides[get_connection_lease] = lambda: (
        lambda: nullcontext(rollback)
    )
    with TestClient(app) as started:
        yield started
    app.dependency_overrides.clear()


def register(client: TestClient, rollback: Any, label: str) -> dict[str, str]:
    with rollback.cursor() as cur:
        cur.execute(
            "insert into invite_tokens (token_sha256, label) values (%s, %s)",
            (hash_invite_token(f"invite-{label}"), f"products-{label}"),
        )
    response = client.post(
        "/msp/v0/register",
        json={
            "invite_token": f"invite-{label}",
            "registration_key": f"key-{label}",
            "name": f"station-{label}",
            "operator": "meridian",
            "location": {"lat": 12.9716, "lon": 77.5946, "alt_m": 920},
            "simulated": False,
            "capabilities": [
                {
                    "band": "vhf",
                    "freq_min_hz": 136000000,
                    "freq_max_hz": 138000000,
                    "modes": ["lrpt"],
                    "polarisation": "rhcp",
                    "tracking": False,
                    "min_elevation_deg": 10,
                }
            ],
            "client": {"impl": "meridian-reference", "version": "0.1.0"},
        },
        headers=CURRENT,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return {"station_id": body["station_id"], "token": body["token"]}


def issue_assignment(rollback: Any, station_id: str, assignment_id: str) -> None:
    with rollback.cursor() as cur:
        cur.execute(
            "insert into satellites (satellite_id, name) values (%s, %s)"
            " on conflict do nothing",
            (SATELLITE_ID, "Meteor-M N2-4"),
        )
        cur.execute(
            "insert into element_sets (satellite_id, epoch, line1, line2, source)"
            " values (%s, %s, %s, %s, 'manual')"
            " on conflict on constraint element_set_content_unique do nothing",
            (SATELLITE_ID, recent(hours=-24), LINE1, LINE2),
        )
        cur.execute(
            "select id from element_sets where satellite_id = %s limit 1",
            (SATELLITE_ID,),
        )
        (element_set_id,) = cur.fetchone()
        cur.execute(
            "insert into passes (satellite_id, station_id, aos, los,"
            " max_elevation_deg, max_elevation_at, aos_azimuth_deg, los_azimuth_deg,"
            " element_set_id, min_elevation_deg)"
            " values (%s, %s, %s, %s, 61.4, %s, 10.0, 200.0, %s, 10.0) returning id",
            (
                SATELLITE_ID,
                station_id,
                recent(),
                recent(minutes=11),
                recent(minutes=5),
                element_set_id,
            ),
        )
        (pass_id,) = cur.fetchone()
        cur.execute(
            "insert into assignments (assignment_id, pass_id, station_id, start_at,"
            " end_at, centre_freq_hz, mode, timing_uncertainty_s, reason, state)"
            " values (%s, %s, %s, %s, %s, 137900000, 'lrpt', 4.2, 'fixture',"
            " 'in_progress')",
            (assignment_id, pass_id, station_id, recent(), recent(minutes=11)),
        )


def auth(station: dict[str, str]) -> dict[str, str]:
    return {**CURRENT, "Authorization": f"Bearer {station['token']}"}


def declare(
    client: TestClient, rollback: Any, label: str, sha: str, size: int
) -> dict[str, str]:
    """A station that has reported one observation declaring one product."""
    station = register(client, rollback, label)
    assignment_id = f"as_{label}"
    issue_assignment(rollback, station["station_id"], assignment_id)
    response = client.post(
        "/msp/v0/observations",
        json={
            "assignment_id": assignment_id,
            "station_id": station["station_id"],
            "started_at": stamp(recent()),
            "ended_at": stamp(recent(minutes=11)),
            "outcome": "decoded",
            "signal": {
                "detected": True,
                "first_detection_at": stamp(recent(seconds=35)),
                "peak_snr_db": 11.4,
                "doppler_samples": [
                    {"t": stamp(recent(seconds=35)), "offset_hz": 3140}
                ],
            },
            "products": [
                {
                    "kind": "image",
                    "sha256": sha,
                    "size_bytes": size,
                    "uri": f"station:products/{sha}",
                }
            ],
        },
        headers=auth(station),
    )
    assert response.status_code == 200, response.text
    return station


@pytest.fixture
def station(client: TestClient, rollback: Any) -> dict[str, str]:
    return declare(client, rollback, "primary", IMAGE_SHA, len(IMAGE))


def put(
    client: TestClient, station: dict[str, str], body: bytes, sha: str = IMAGE_SHA
) -> Any:
    return client.put(f"/msp/v0/products/{sha}", content=body, headers=auth(station))


def blobs(rollback: Any) -> list[tuple[Any, ...]]:
    with rollback.cursor() as cur:
        cur.execute(
            "select encode(sha256, 'hex'), size_bytes, station_id, simulated"
            " from product_blobs"
        )
        return list(cur.fetchall())


def stored(products_dir: Path) -> list[Path]:
    return sorted(p for p in products_dir.rglob("*") if p.is_file())


def test_a_declared_product_is_kept_and_acknowledged(
    client: TestClient, rollback: Any, station: dict[str, str], products_dir: Path
) -> None:
    response = put(client, station, IMAGE)

    assert response.status_code == 201
    assert response.json() == {"sha256": IMAGE_SHA, "size_bytes": len(IMAGE)}
    assert stored(products_dir) == [products_dir / IMAGE_SHA[:2] / IMAGE_SHA]
    assert blobs(rollback) == [(IMAGE_SHA, len(IMAGE), station["station_id"], False)]


def test_a_resend_is_acknowledged_the_same_way_with_200(
    client: TestClient, rollback: Any, station: dict[str, str]
) -> None:
    first = put(client, station, IMAGE)

    again = put(client, station, IMAGE)

    assert again.status_code == 200
    assert again.json() == first.json()
    assert len(blobs(rollback)) == 1


def test_bytes_that_are_not_the_product_are_refused(
    client: TestClient, rollback: Any, station: dict[str, str], products_dir: Path
) -> None:
    response = put(client, station, b"x" * len(IMAGE))

    assert response.status_code == 422
    assert response.json()["error"] == "hash_mismatch"
    assert stored(products_dir) == []
    assert blobs(rollback) == []


@pytest.mark.parametrize("body", [IMAGE + b"!", IMAGE[:-1]], ids=["over", "under"])
def test_a_body_that_is_not_the_declared_size_is_malformed(
    client: TestClient,
    rollback: Any,
    station: dict[str, str],
    products_dir: Path,
    body: bytes,
) -> None:
    response = put(client, station, body)

    assert response.status_code == 400
    assert response.json()["error"] == "malformed"
    assert stored(products_dir) == []
    assert blobs(rollback) == []


def test_another_stations_product_reads_as_never_declared(
    client: TestClient, rollback: Any, station: dict[str, str], products_dir: Path
) -> None:
    other = register(client, rollback, "other")

    theirs = put(client, other, IMAGE)
    nobodys = put(client, station, b"\0" * 8, sha=hashlib.sha256(b"\0" * 8).hexdigest())

    assert theirs.status_code == nobodys.status_code == 404
    assert theirs.json() == nobodys.json()
    assert theirs.json()["error"] == "unknown_product"
    assert stored(products_dir) == []


@pytest.mark.usefixtures("station")
def test_without_a_token_nothing_is_read(
    client: TestClient, products_dir: Path
) -> None:
    response = client.put(
        f"/msp/v0/products/{IMAGE_SHA}", content=IMAGE, headers=CURRENT
    )

    assert response.status_code == 401
    assert response.json()["error"] == "unauthorized"
    assert stored(products_dir) == []


@pytest.mark.parametrize("sha", [IMAGE_SHA.upper(), IMAGE_SHA[:-1], "not-a-hash"])
def test_a_path_that_is_not_a_lowercase_sha256_is_malformed(
    client: TestClient, station: dict[str, str], sha: str
) -> None:
    response = put(client, station, IMAGE, sha=sha)

    assert response.status_code == 400
    assert response.json()["error"] == "malformed"


def test_the_reference_client_sends_what_it_declared(
    client: TestClient, rollback: Any, tmp_path: Path, products_dir: Path
) -> None:
    """The client's queue and transport against the real endpoint, end to end."""
    station = register(client, rollback, "reference")
    issue_assignment(rollback, station["station_id"], "as_reference")
    source = tmp_path / "image.png"
    source.write_bytes(IMAGE)
    store = ProductStore(tmp_path / "state" / "products")
    sha = store.keep(source)
    assert sha == IMAGE_SHA
    outbox = ObservationQueue(tmp_path / "state" / "outbox")
    outbox.enqueue(
        {
            "assignment_id": "as_reference",
            "station_id": station["station_id"],
            "started_at": stamp(recent()),
            "ended_at": stamp(recent(minutes=11)),
            "outcome": "decoded",
            "signal": {
                "detected": True,
                "first_detection_at": stamp(recent(seconds=35)),
                "peak_snr_db": 11.4,
            },
            "products": [HeldProduct("image", sha, len(IMAGE)).as_declared()],
        }
    )
    uploads = UploadQueue(tmp_path / "state" / "uploads")

    with MspTransport(
        "http://platform.test",
        bearer_token=station["token"],
        http_transport=client._transport,
    ) as msp:
        assert submit_pending(msp, outbox, datetime.now(UTC), uploads).submitted
        sent = upload_next(msp, uploads, store)

    assert sent.sent == IMAGE_SHA
    assert uploads.pending() == []
    assert (products_dir / sha[:2] / sha).read_bytes() == IMAGE
    assert blobs(rollback) == [(sha, len(IMAGE), station["station_id"], False)]
