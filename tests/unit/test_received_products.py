"""``meridian.observations.received_products`` against a real temporary directory.

The platform's promise is that a file under a hash's name is complete and is
the bytes that hash names. Each refusal is checked to leave nothing behind.

Reference: docs/DECISIONS.md D-392.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from meridian.observations.received_products import (
    HashMismatchError,
    ReceivedProducts,
    SizeMismatchError,
    StoredProduct,
)

BODY = b"an LRPT image, or enough of one" * 1000
SHA = hashlib.sha256(BODY).hexdigest()


async def _chunks(body: bytes, size: int = 4096) -> AsyncIterator[bytes]:
    for start in range(0, len(body), size):
        yield body[start : start + size]


def receive(store: ReceivedProducts, body: bytes, sha: str, size: int) -> StoredProduct:
    return asyncio.run(store.receive(sha, size, _chunks(body)))


def files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file())


def test_a_product_is_kept_under_its_hash(tmp_path: Path) -> None:
    store = ReceivedProducts(tmp_path)

    stored = receive(store, BODY, SHA, len(BODY))

    assert stored == StoredProduct(sha256=SHA, size_bytes=len(BODY), written=True)
    assert files(tmp_path) == [tmp_path / SHA[:2] / SHA]
    assert store.path_for(SHA).read_bytes() == BODY
    assert store.holds(SHA)


def test_a_resend_changes_nothing(tmp_path: Path) -> None:
    store = ReceivedProducts(tmp_path)
    receive(store, BODY, SHA, len(BODY))
    before = store.path_for(SHA).stat().st_mtime_ns

    again = receive(store, BODY, SHA, len(BODY))

    assert again.written is False
    assert store.path_for(SHA).stat().st_mtime_ns == before
    assert files(tmp_path) == [store.path_for(SHA)]


def test_bytes_that_are_not_the_named_product_are_not_kept(tmp_path: Path) -> None:
    store = ReceivedProducts(tmp_path)
    other = b"x" * len(BODY)

    with pytest.raises(HashMismatchError):
        receive(store, other, SHA, len(other))

    assert files(tmp_path) == []


@pytest.mark.parametrize("body", [BODY + b"!", BODY[:-1]], ids=["long", "short"])
def test_a_body_of_the_wrong_length_is_not_kept(tmp_path: Path, body: bytes) -> None:
    store = ReceivedProducts(tmp_path)

    with pytest.raises(SizeMismatchError):
        receive(store, body, SHA, len(BODY))

    assert files(tmp_path) == []


def test_reading_stops_at_the_declared_size(tmp_path: Path) -> None:
    """A body that never ends is refused at the size, not read to its end."""
    read: list[int] = []

    async def endless() -> AsyncIterator[bytes]:
        while True:
            read.append(1)
            yield b"\0" * 1024

    store = ReceivedProducts(tmp_path)
    with pytest.raises(SizeMismatchError):
        asyncio.run(store.receive(SHA, 10 * 1024, endless()))

    assert len(read) == 11
    assert files(tmp_path) == []
