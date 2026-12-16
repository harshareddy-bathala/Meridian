"""``PUT /msp/v0/products/{sha256}`` — a station sends a product it declared (MSP §4.5).

The body is the product's raw bytes. The platform keeps them only if this
station declared a product with that hash in one of its own observations, the
body is exactly the declared size, and its sha256 is the one in the path
(D-392). Anything else is refused and nothing is kept.

**No database connection is held while the bytes arrive.** A product is
megabytes over a station's uplink, which can take minutes. The bearer token
and the declaration are checked in one short transaction before the body is
read, and the platform's record that it holds the bytes is written in a second
one after they are on disk. The pool is never emptied by slow stations.

**A resend is answered without reading the body.** The name is the hash, so a
product already held is the same bytes, and the answer is the acknowledgement
the first upload received, with ``200`` rather than ``201``.

Reference: docs/MSP-SPEC.md §4.5, §6; docs/DECISIONS.md D-029, D-176, D-392.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from starlette.concurrency import run_in_threadpool

from meridian.api.dependencies import (
    ConnectionLease,
    get_authenticated_station_id,
    get_connection_lease,
)
from meridian.api.errors import HASH_MISMATCH, MALFORMED, UNKNOWN_PRODUCT, MspError
from meridian.config import Settings
from meridian.observations.received_products import (
    HashMismatchError,
    ReceivedProducts,
    SizeMismatchError,
)
from meridian.store.product_blobs import (
    Declared,
    find_declared_product,
    record_product_blob,
)

__all__ = ["router"]

_log = logging.getLogger(__name__)

router = APIRouter()

PRODUCT_UPLOADS = Counter(
    "meridian_msp_product_uploads",
    "Product uploads answered, by result and whether simulated.",
    ["result", "simulated"],
)

_SHA256 = re.compile(r"[0-9a-f]{64}")

UNKNOWN_PRODUCT_MESSAGE = "This station declared no product with that sha256."
"""The same words whether another station declared it or nobody did, so a token
holder cannot learn which hashes other stations hold."""

NOT_KEPT_MESSAGE = "This platform keeps no product bytes."
SIZE_MESSAGE = "The body must be exactly the product's declared size_bytes."
HASH_MESSAGE = "The body's sha256 is not the one in the path."


@dataclass(frozen=True, slots=True)
class _Admitted:
    station_id: str
    declared: Declared
    sha256: str


@router.put("/products/{sha256}")
async def put_product(
    sha256: str,
    request: Request,
    authorization: str | None = Header(default=None),
    content_length: int | None = Header(default=None),
    lease: ConnectionLease = Depends(get_connection_lease),
) -> JSONResponse:
    """Keep the bytes of a product this station declared (MSP §4.5).

    Returns:
        ``{"sha256": ..., "size_bytes": ...}``, at ``201`` when this request
        stored them and ``200`` when the platform already held them.

    Raises:
        MspError: ``unauthorized`` (401); ``malformed`` (400) for a path that is
            not a lowercase hex sha256 or a body that is not the declared size;
            ``unknown_product`` (404) when this station declared no such
            product; ``hash_mismatch`` (422) when the bytes are not the named
            ones.
    """
    if not _SHA256.fullmatch(sha256):
        raise MspError(MALFORMED, "The path must name a lowercase hex sha256.")
    settings = cast(Settings, request.app.state.settings)
    digest = bytes.fromhex(sha256)

    admitted = await run_in_threadpool(_admit, lease, settings, authorization, digest)
    if not settings.products_dir:
        raise MspError(UNKNOWN_PRODUCT, NOT_KEPT_MESSAGE)
    size_bytes = admitted.declared.size_bytes
    if size_bytes is None:
        size_bytes = content_length
    if size_bytes is None or content_length != size_bytes:
        _count("refused", admitted.declared)
        raise MspError(MALFORMED, SIZE_MESSAGE)

    store = ReceivedProducts(Path(settings.products_dir))
    already = admitted.declared.held and await run_in_threadpool(store.holds, sha256)
    if not already:
        already = not await _keep(store, request, lease, size_bytes, admitted)
    _count("held" if already else "stored", admitted.declared)
    return JSONResponse(
        {"sha256": sha256, "size_bytes": size_bytes},
        status_code=200 if already else 201,
    )


async def _keep(
    store: ReceivedProducts,
    request: Request,
    lease: ConnectionLease,
    size_bytes: int,
    admitted: _Admitted,
) -> bool:
    """Store the body and record it; ``False`` if another upload recorded it first."""
    sha256 = admitted.sha256
    try:
        await store.receive(sha256, size_bytes, request.stream())
    except SizeMismatchError as exc:
        _count("refused", admitted.declared)
        raise MspError(MALFORMED, SIZE_MESSAGE) from exc
    except HashMismatchError as exc:
        _count("hash_mismatch", admitted.declared)
        _log.warning(
            "station %s sent bytes that are not %s", admitted.station_id, sha256
        )
        raise MspError(HASH_MISMATCH, HASH_MESSAGE) from exc
    digest = bytes.fromhex(sha256)
    return await run_in_threadpool(_record, lease, digest, size_bytes, admitted)


def _admit(
    lease: ConnectionLease, settings: Settings, authorization: str | None, digest: bytes
) -> _Admitted:
    """Authenticate, and find this station's declaration of the product."""
    with lease() as conn:
        station_id = get_authenticated_station_id(authorization, conn, settings)
        declared = find_declared_product(conn, station_id=station_id, sha256=digest)
    if declared is None:
        raise MspError(UNKNOWN_PRODUCT, UNKNOWN_PRODUCT_MESSAGE)
    return _Admitted(station_id=station_id, declared=declared, sha256=digest.hex())


def _record(
    lease: ConnectionLease, digest: bytes, size_bytes: int, admitted: _Admitted
) -> bool:
    with lease() as conn:
        return record_product_blob(
            conn,
            sha256=digest,
            size_bytes=size_bytes,
            station_id=admitted.station_id,
            simulated=admitted.declared.simulated,
        )


def _count(result: str, declared: Declared) -> None:
    simulated = "true" if declared.simulated else "false"
    PRODUCT_UPLOADS.labels(result=result, simulated=simulated).inc()
