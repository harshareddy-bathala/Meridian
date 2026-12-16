"""``meridian_client.product_uploads``: what is queued, what is sent, what ends it.

The platform is ``httpx.MockTransport`` answering MSP §4.5 as the real endpoint
does; ``tests/msp_conformance/test_products_endpoint.py`` pins the real one.

Reference: docs/DECISIONS.md D-392, D-393.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from meridian_client.observation_queue import ObservationQueue
from meridian_client.observation_submission import submit_pending
from meridian_client.product_uploads import (
    UploadQueue,
    Uploads,
    declared_products,
    upload_next,
)
from meridian_client.reception.product_store import ProductStore
from meridian_client.transport import MspTransport, RetryPolicy

Answer = Callable[[httpx.Request], httpx.Response]


def ok(request: httpx.Request) -> httpx.Response:
    sha = request.url.path.rsplit("/", 1)[1]
    return httpx.Response(201, json={"sha256": sha, "size_bytes": len(request.content)})


def refuse(code: str, status: int) -> Answer:
    def answer(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": code, "message": "no"})

    return answer


class Platform:
    def __init__(self, answer: Answer = ok) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        if request.url.path == "/msp/v0/observations":
            body = json.loads(request.content)
            ack = {
                "observation_id": "ob_05601bd09768",
                "assignment_id": body["assignment_id"],
            }
            return httpx.Response(200, json={**ack, "superseded": False})
        return self.answer(request)


def transport(platform: Platform) -> MspTransport:
    return MspTransport(
        "http://platform.test",
        bearer_token="token",
        retry=RetryPolicy(attempts=1),
        http_transport=httpx.MockTransport(platform),
    )


def kept(tmp_path: Path, content: bytes) -> tuple[ProductStore, str]:
    source = tmp_path / "image.png"
    source.write_bytes(content)
    store = ProductStore(tmp_path / "products")
    sha = store.keep(source)
    assert sha is not None
    return store, sha


def declaration(sha: str) -> dict[str, object]:
    return {
        "kind": "image",
        "sha256": sha,
        "size_bytes": 3,
        "uri": f"station:products/{sha}",
    }


def test_only_products_this_station_holds_are_taken_from_a_declaration() -> None:
    held = "a" * 64
    body = {
        "products": [
            declaration(held),
            {"kind": "image", "sha256": "b" * 64, "uri": "file:///elsewhere"},
            {"kind": "image", "sha256": "not-a-hash"},
            "not an object",
        ]
    }

    assert declared_products(body) == [held]
    assert declared_products({}) == []


def test_a_product_is_queued_when_its_observation_is_acknowledged(
    tmp_path: Path,
) -> None:
    outbox = ObservationQueue(tmp_path / "outbox")
    sha = hashlib.sha256(b"abc").hexdigest()
    outbox.enqueue(observation(sha))
    uploads = UploadQueue(tmp_path / "uploads")
    platform = Platform()

    with transport(platform) as msp:
        run = submit_pending(msp, outbox, _now(), uploads)

    assert run.submitted == ("as_1",)
    assert uploads.pending() == [sha]


def test_without_an_upload_queue_nothing_is_queued(tmp_path: Path) -> None:
    outbox = ObservationQueue(tmp_path / "outbox")
    sha = hashlib.sha256(b"abc").hexdigest()
    outbox.enqueue(observation(sha))

    with transport(Platform()) as msp:
        submit_pending(msp, outbox, _now())

    assert not (tmp_path / "uploads").exists()


def test_one_product_is_sent_per_call_and_then_dequeued(tmp_path: Path) -> None:
    store, first = kept(tmp_path, b"first product")
    second = store.keep(_write(tmp_path / "b", b"second product"))
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(first)
    queue.add(second or "")
    platform = Platform()

    with transport(platform) as msp:
        run = upload_next(msp, queue, store)

    (request,) = platform.requests
    assert request.method == "PUT"
    assert request.url.path == f"/msp/v0/products/{run.sent}"
    assert request.headers["content-type"] == "application/octet-stream"
    assert request.headers["msp-version"] == "0.4"
    assert hashlib.sha256(request.content).hexdigest() == run.sent
    assert len(queue.pending()) == 1


@pytest.mark.parametrize(
    ("code", "status"),
    [("unknown_product", 404), ("hash_mismatch", 422), ("malformed", 400)],
)
def test_a_final_refusal_ends_the_entry(tmp_path: Path, code: str, status: int) -> None:
    store, sha = kept(tmp_path, b"product")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)

    with transport(Platform(refuse(code, status))) as msp:
        run = upload_next(msp, queue, store)

    assert run.sent is None
    assert queue.pending() == []


@pytest.mark.parametrize(
    ("code", "status"), [("rate_limited", 429), ("server_error", 500)]
)
def test_a_passing_refusal_keeps_the_entry(
    tmp_path: Path, code: str, status: int
) -> None:
    store, sha = kept(tmp_path, b"product")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)

    with transport(Platform(refuse(code, status))) as msp:
        run = upload_next(msp, queue, store)

    assert run == run.__class__()
    assert queue.pending() == [sha]


def test_an_unreachable_platform_keeps_the_entry(tmp_path: Path) -> None:
    store, sha = kept(tmp_path, b"product")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with transport(Platform(down)) as msp:
        upload_next(msp, queue, store)

    assert queue.pending() == [sha]


def test_a_revoked_token_stops_the_station(tmp_path: Path) -> None:
    store, sha = kept(tmp_path, b"product")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)

    with transport(Platform(refuse("unauthorized", 401))) as msp:
        run = Uploads(queue, store).send_next(msp)

    assert run.stop_reason == "unauthorized"
    assert queue.pending() == [sha]


def test_a_product_evicted_before_it_was_sent_is_dropped_unsent(tmp_path: Path) -> None:
    store, sha = kept(tmp_path, b"product")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)
    (tmp_path / "products" / sha).unlink()
    platform = Platform()

    with transport(platform) as msp:
        run = upload_next(msp, queue, store)

    assert run.sent is None
    assert platform.requests == []
    assert queue.pending() == []


def test_queueing_twice_is_queueing_once(tmp_path: Path) -> None:
    queue = UploadQueue(tmp_path / "uploads")
    sha = "c" * 64

    queue.add(sha)
    queue.add(sha)

    assert queue.pending() == [sha]
    with pytest.raises(ValueError, match="sha256"):
        queue.add("../escape")


def _write(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path


def _now() -> datetime:
    return datetime.now(UTC)


def observation(sha: str) -> dict[str, object]:
    started = _now().isoformat().replace("+00:00", "Z")
    return {
        "assignment_id": "as_1",
        "started_at": started,
        "products": [declaration(sha)],
    }


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, b"<html>offline</html>"),
        (201, b"{}"),
        (200, b"[]"),
        (201, b'{"sha256":"other","size_bytes":1}'),
        (200, b'{"sha256":"HASH","size_bytes":2}'),
        (201, b'{"sha256":"HASH","size_bytes":true}'),
        (200, b'{"sha256":"HASH","size_bytes":1.0}'),
        (202, b'{"sha256":"HASH","size_bytes":1}'),
        (307, b""),
        (404, b'{"error":"not_found","message":"older platform"}'),
    ],
)
def test_only_an_acknowledgement_of_these_bytes_ends_the_upload(
    tmp_path: Path, status: int, body: bytes
) -> None:
    store, sha = kept(tmp_path, b"x")
    queue = UploadQueue(tmp_path / "uploads")
    queue.add(sha)

    def answer(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=body.replace(b"HASH", sha.encode()))

    with transport(Platform(answer)) as msp:
        assert upload_next(msp, queue, store).sent is None
    assert queue.pending() == [sha]
