"""An owner reads the reports written for their station, in the words sent (D-383)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from meridian.api.app import create_app
from meridian.api.dependencies import get_connection
from meridian.notifications.compose import Deployment, queue_due
from meridian.notifications.config import NotificationsConfig, Recipient
from meridian.notifications.send import regenerate
from meridian.registry.pepper_rotation import Peppers
from meridian.store.owner_keys import create_owner_key
from meridian.store.report_deliveries import find_deliveries

pytestmark = pytest.mark.integration

NOW = datetime(2026, 10, 14, 11, 30, tzinfo=UTC)
DEPLOYMENT = Deployment(
    classification_method="classification-1",
    classification_sha256=bytes([5]) * 32,
    diagnosis_method="diagnosis-1",
    diagnosis_sha256=bytes([6]) * 32,
    verdict_method="verdict-1:abcdefabcdef",
)
PEPPER = "owner-reports-pepper"
HEADER = {"X-Meridian-Owner": "1"}


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    with conn.transaction(force_rollback=True):
        yield conn


@pytest.fixture
def client(
    database_url: str, rollback: Any, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("TOKEN_HASH_PEPPER", PEPPER)
    app = create_app()
    app.dependency_overrides[get_connection] = lambda: rollback
    with TestClient(app, base_url="https://testserver") as started:
        yield started
    app.dependency_overrides.clear()


def test_an_owner_reads_their_reports_as_sent_and_no_one_elses(
    client: TestClient, world: Any
) -> None:
    mine = world.station("st-owned")
    theirs = world.station("st-theirs")
    for station, assignment in ((mine, "a-mine"), (theirs, "a-theirs")):
        subject = world.assignment(station, assignment, state="reported")
        world.rows.observation(subject)
        world.classified(subject, "successful_reception")
        world.verdict(subject, 0.82)
    listing = NotificationsConfig(
        stations=(
            Recipient(mine, "email", weekly=False),
            Recipient(theirs, "email", weekly=False),
        ),
        wait_s=6 * 3_600,
    )
    assert queue_due(world.conn, listing, DEPLOYMENT, NOW).passes == 2
    key, _ = create_owner_key(world.conn, Peppers(PEPPER), mine)
    client.post("/owner/v1/session", json={"key": key}, headers=HEADER)

    answer = client.get("/owner/v1/station/reports")

    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-store"
    [report] = answer.json()
    [stored] = find_deliveries(world.conn, station_id=mine)
    sent = regenerate(world.conn, stored).rendered
    assert (report["id"], report["kind"]) == (stored.id, "pass")
    assert (report["subject"], report["body"]) == (sent.subject, sent.body)
