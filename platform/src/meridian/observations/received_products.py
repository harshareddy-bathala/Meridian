"""The platform's copy of a station's products, kept by their hash (D-392).

A station declares each product it holds in its observation, as a kind, a
sha256 and a size (D-176). Under MSP 0.4 it may then send the bytes, and this
module keeps them: streamed to a temporary file beside the store, hashed as
they arrive, synced, and given their name only if the hash is the one the
station declared. A file here is therefore always complete and always the
bytes its name says.

**Content-addressed, so a resend is a no-op.** The name is the hash, and the
same hash is the same bytes, so a second upload of one product finds the name
taken and changes nothing. Two uploads racing to the same name write the same
bytes, and the rename makes either one the file.

**Files only.** Whether a station may send a hash, and the row that records
the platform holds it, are the endpoint's and the store's
(:mod:`meridian.api.msp.products`, :mod:`meridian.store.product_blobs`).

Reference: docs/MSP-SPEC.md §4.5; docs/DECISIONS.md D-029, D-176, D-392.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import AsyncIterable
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from starlette.concurrency import run_in_threadpool

__all__ = [
    "HashMismatchError",
    "ReceivedProducts",
    "SizeMismatchError",
    "StoredProduct",
]


class SizeMismatchError(ValueError):
    """The body was longer or shorter than the product it claims to be."""


class HashMismatchError(ValueError):
    """The body's sha256 is not the one in the request's path."""


@dataclass(frozen=True, slots=True)
class StoredProduct:
    """A product the platform now holds."""

    sha256: str
    size_bytes: int
    written: bool
    """``False`` when the file was already there: a resend, or a race lost."""


@dataclass(frozen=True, slots=True)
class ReceivedProducts:
    """A directory of products, each at ``<root>/<first two hex>/<sha256>``."""

    root: Path

    def path_for(self, sha256: str) -> Path:
        """Where the product with this lowercase hex hash is kept."""
        return self.root / sha256[:2] / sha256

    def holds(self, sha256: str) -> bool:
        """Whether the product's file is already here."""
        return self.path_for(sha256).is_file()

    async def receive(
        self, sha256: str, size_bytes: int, chunks: AsyncIterable[bytes]
    ) -> StoredProduct:
        """Keep the body as the product ``sha256``, or keep nothing.

        Args:
            sha256: The hash the request names, lowercase hex.
            size_bytes: Exactly how long the body must be.
            chunks: The body, as it arrives.

        Returns:
            What is now held, and whether this call wrote it.

        Raises:
            SizeMismatchError: The body ran past ``size_bytes`` (reading stops
                there) or ended short of it.
            HashMismatchError: The bytes are not the ones named.
        """
        target = self.path_for(sha256)
        await run_in_threadpool(target.parent.mkdir, parents=True, exist_ok=True)
        stream = await run_in_threadpool(_open_beside, target.parent)
        temporary = Path(stream.name)
        try:
            digest = await _copy(chunks, stream, size_bytes)
            await run_in_threadpool(_sync_and_close, stream)
            if digest != sha256:
                raise HashMismatchError(digest)
            written = await run_in_threadpool(_publish, temporary, target)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)
        return StoredProduct(sha256=sha256, size_bytes=size_bytes, written=written)


async def _copy(chunks: AsyncIterable[bytes], stream: IO[bytes], limit: int) -> str:
    """Write the body to ``stream`` while hashing it; return the hex digest."""
    digest = hashlib.sha256()
    received = 0
    async for chunk in chunks:
        received += len(chunk)
        if received > limit:
            raise SizeMismatchError(f"more than {limit} bytes")
        digest.update(chunk)
        await run_in_threadpool(stream.write, chunk)
    if received != limit:
        raise SizeMismatchError(f"{received} of {limit} bytes")
    return digest.hexdigest()


def _open_beside(directory: Path) -> IO[bytes]:
    """A private temporary file on the store's filesystem, so a rename is atomic."""
    return tempfile.NamedTemporaryFile(mode="w+b", dir=directory, delete=False)


def _sync_and_close(stream: IO[bytes]) -> None:
    stream.flush()
    os.fsync(stream.fileno())
    stream.close()


def _publish(temporary: Path, target: Path) -> bool:
    """Name the complete file; ``False`` if the name already held it."""
    if target.is_file():
        return False
    temporary.chmod(0o640)
    temporary.replace(target)
    descriptor = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return True
