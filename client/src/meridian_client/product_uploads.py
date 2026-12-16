"""Sending declared products' bytes to the platform, one per tick (D-393).

Under MSP 0.4 a station may send the bytes of a product it declared (§4.5). The
reference client does so only when its file says ``[products] upload = true``:
a station's uplink, and what crosses it, are its owner's to decide.

**A product is queued when the platform acknowledges the observation that
declared it**, not when it is kept. The platform accepts only a product it has
on record as declared, so sending one earlier would be refused, and the
observation's acknowledgement is the moment that record exists. The queue is a
directory of empty files named by hash, so queueing twice is queueing once and
a restart loses nothing.

**One product per tick.** A product is megabytes, and the tick also carries the
heartbeat that says the station is alive. Sending one each tick drains a day's
products in minutes without letting a backlog delay a heartbeat by more than
one upload.

**What ends an entry.** An acknowledgement, ``201`` or ``200``. A refusal that
sending the same bytes again cannot change: ``unknown_product``,
``hash_mismatch`` or ``malformed``. Or the product leaving the station's store
before it was sent, evicted by the cap. Every other failure leaves it queued for
the next tick, which is also what an outage looks like (D-129).

Reference: docs/MSP-SPEC.md §4.5, §6; docs/DECISIONS.md D-024, D-129, D-176,
D-392, D-393.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx

from meridian_client.reception.product_store import ProductStore
from meridian_client.transport import UNAUTHORIZED, MspTransport, ProtocolError

__all__ = [
    "FINAL_REFUSALS",
    "UploadQueue",
    "UploadRun",
    "Uploads",
    "acknowledgement",
    "declared_products",
    "upload_next",
]

_log = logging.getLogger(__name__)

_HASH = re.compile(r"[0-9a-f]{64}")

FINAL_REFUSALS = frozenset({"unknown_product", "hash_mismatch", "malformed"})
"""MSP §6 codes after which sending the same bytes again cannot succeed."""

HELD_PREFIX = "station:products/"
"""The ``uri`` the reference client declares a product it holds under (D-176)."""


def declared_products(body: Mapping[str, object]) -> list[str]:
    """The hashes of the products an observation declares this station holds."""
    products = body.get("products")
    if not isinstance(products, list):
        return []
    hashes: list[str] = []
    for element in products:
        if not isinstance(element, dict):
            continue
        sha256 = element.get("sha256")
        uri = element.get("uri")
        if (
            isinstance(sha256, str)
            and _HASH.fullmatch(sha256)
            and uri == HELD_PREFIX + sha256
        ):
            hashes.append(sha256)
    return hashes


class UploadQueue:
    """Products waiting to be sent, as empty files named by hash.

    Args:
        root: The directory, created on first use.
    """

    def __init__(self, root: Path) -> None:
        """Hold the location; nothing is touched until a product is added."""
        self._root = root

    def add(self, sha256: str) -> None:
        """Queue a product; queueing one already queued changes nothing.

        The name is synced to disk before this returns, because the caller
        discards the observation next, and a power cut between the two must not
        leave the product neither queued nor reported.
        """
        if _HASH.fullmatch(sha256) is None:
            raise ValueError(f"not a lowercase sha256: {sha256!r}")
        self._root.mkdir(parents=True, exist_ok=True)
        (self._root / sha256).touch(exist_ok=True)
        if os.name != "posix":
            return
        descriptor = os.open(self._root, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def pending(self) -> list[str]:
        """Queued hashes, oldest first."""
        if not self._root.is_dir():
            return []
        entries = [p for p in self._root.iterdir() if _HASH.fullmatch(p.name)]
        return [
            p.name
            for p in sorted(entries, key=lambda p: (p.stat().st_mtime_ns, p.name))
        ]

    def discard(self, sha256: str) -> None:
        """Take a product off the queue."""
        (self._root / sha256).unlink(missing_ok=True)


@dataclass(frozen=True, slots=True)
class UploadRun:
    """What one tick's upload did."""

    sent: str | None = None
    """The product the platform acknowledged this tick, if any."""

    stop_reason: str | None = None
    """Set only when the station must stop: a revoked token (D-024)."""


@dataclass(frozen=True, slots=True)
class Uploads:
    """A station's upload queue and the store its products are read from."""

    queue: UploadQueue
    store: ProductStore

    def send_next(self, transport: MspTransport) -> UploadRun:
        """Send the oldest queued product still held; see :func:`upload_next`."""
        return upload_next(transport, self.queue, self.store)


def upload_next(
    transport: MspTransport, queue: UploadQueue, store: ProductStore
) -> UploadRun:
    """Send the oldest queued product the station still holds, if any.

    Products evicted before they were sent are dropped on the way, with a
    warning; the platform keeps their declaration, as it always has (D-176).
    At most one product's bytes cross the network per call.
    """
    for sha256 in queue.pending():
        content = store.read(sha256)
        if content is None:
            _log.warning(
                "product %s left the store before it was sent; it stays declared"
                " as held by this station only",
                sha256,
            )
            queue.discard(sha256)
            continue
        return _send(transport, queue, sha256, content)
    return UploadRun()


def _send(
    transport: MspTransport, queue: UploadQueue, sha256: str, content: bytes
) -> UploadRun:
    try:
        acknowledgement(transport.put_product(sha256, content), sha256, len(content))
    except ProtocolError as exc:
        if exc.code == UNAUTHORIZED:
            return UploadRun(stop_reason=UNAUTHORIZED)
        if exc.code in FINAL_REFUSALS:
            _log.error(
                "the platform refused product %s (%s) and will refuse it again;"
                " not sending it any more: %s",
                sha256,
                exc.code,
                exc,
            )
            queue.discard(sha256)
        else:
            _log.warning("product %s not sent this time: %s", sha256, exc)
        return UploadRun()
    except httpx.HTTPError as exc:
        _log.warning(
            "product %s not sent: the platform could not be reached: %s", sha256, exc
        )
        return UploadRun()
    queue.discard(sha256)
    _log.info("product %s sent to the platform", sha256)
    return UploadRun(sent=sha256)


def acknowledgement(
    response: httpx.Response, sha256: str, size_bytes: int
) -> dict[str, object]:
    """The platform's acknowledgement of exactly these bytes, or a retryable error.

    Only a ``200`` or ``201`` whose JSON object names this hash and this byte
    count ends an upload. Anything else — an empty ``{}``, another hash, a
    ``202``, a proxy's HTML page, a redirect — is a ``server_error``, so the
    product stays queued rather than being dropped unsent (found by Codex).
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    if (
        response.status_code in (200, 201)
        and isinstance(body, dict)
        and body.get("sha256") == sha256
        and isinstance(size := body.get("size_bytes"), int)
        and not isinstance(size, bool)
        and size == size_bytes
    ):
        return dict(body)
    message = "The response did not acknowledge this product and byte count."
    raise ProtocolError(response.status_code, "server_error", message)
