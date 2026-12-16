"""Which products a station may send, and the record that the platform holds them.

Reads ``products`` (``deploy/migrations/sql/0023_deferred_storage.sql``) and
writes ``product_blobs`` (``deploy/migrations/sql/0034_product_transfer.sql``).

A station may send only the bytes of a product it declared itself: a
``products`` row with that hash on one of its own observations (D-392). Another
station's declaration does not count, and the lookup does not say whether one
exists, so a token holder cannot learn which hashes other stations hold.

Reference: docs/DECISIONS.md D-176, D-392.
"""

from __future__ import annotations

from dataclasses import dataclass

from meridian.store.stations import Connection

__all__ = ["Declared", "find_declared_product", "record_product_blob"]

_FIND_DECLARED = """
    select p.size_bytes, p.simulated, (b.sha256 is not null) as held
    from products p
    left join product_blobs b on b.sha256 = p.sha256
    where p.station_id = %(station_id)s and p.sha256 = %(sha256)s
    order by p.id
    limit 1
"""

_RECORD_BLOB = """
    insert into product_blobs (sha256, size_bytes, station_id, simulated)
    values (%(sha256)s, %(size_bytes)s, %(station_id)s, %(simulated)s)
    on conflict (sha256) do nothing
"""


@dataclass(frozen=True, slots=True)
class Declared:
    """A product this station declared, as its first declaration stated it."""

    size_bytes: int | None
    """``None`` where the declaration gave no whole-number size (MSP §4.4)."""
    simulated: bool
    held: bool
    """Whether the platform already records holding its bytes."""


def find_declared_product(
    conn: Connection, *, station_id: str, sha256: bytes
) -> Declared | None:
    """The product ``sha256`` as ``station_id`` declared it, or ``None``.

    Args:
        conn: An open connection.
        station_id: The authenticated station.
        sha256: The 32-byte hash.
    """
    with conn.cursor() as cur:
        cur.execute(_FIND_DECLARED, {"station_id": station_id, "sha256": sha256})
        row = cur.fetchone()
    if row is None:
        return None
    size_bytes, simulated, held = row
    return Declared(
        size_bytes=size_bytes if isinstance(size_bytes, int) else None,
        simulated=bool(simulated),
        held=bool(held),
    )


def record_product_blob(
    conn: Connection,
    *,
    sha256: bytes,
    size_bytes: int,
    station_id: str,
    simulated: bool,
) -> bool:
    """Record that the platform holds these bytes; ``False`` if it already did."""
    with conn.cursor() as cur:
        cur.execute(
            _RECORD_BLOB,
            {
                "sha256": sha256,
                "size_bytes": size_bytes,
                "station_id": station_id,
                "simulated": simulated,
            },
        )
        return cur.rowcount == 1
