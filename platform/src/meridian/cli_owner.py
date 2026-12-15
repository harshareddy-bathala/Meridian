"""``meridian owner-key`` — issue, list and revoke station owners' keys (D-381).

A key is printed once, on standard output, and never again: only its hash is
stored. It is handed to the station's owner out of band, like an invite. A key
is bound to one station and identified afterwards by its number, because no
name or label is held for the person who has it (D-107).

Reference: docs/DECISIONS.md D-017, D-107, D-381.
"""

from __future__ import annotations

import argparse
import sys

from meridian.config import load_settings
from meridian.registry.pepper_rotation import Peppers
from meridian.store import owner_keys
from meridian.store.invites import Connection
from meridian.store.pool import DatabaseUnreachableError, connect_once

__all__ = ["add_owner_key_parser", "run_owner_key"]

EXIT_FAILED = 1


def add_owner_key_parser(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    """Wire ``meridian owner-key`` and its three actions."""
    owner = subcommands.add_parser(
        "owner-key", help="issue, list and revoke station owners' sign-in keys"
    )
    actions = owner.add_subparsers(dest="action", metavar="<action>")
    create = actions.add_parser(
        "create", help="issue a key for a station; printed once"
    )
    create.add_argument("--station-id", required=True)
    listed = actions.add_parser("list", help="show keys by number, never the keys")
    listed.add_argument("--station-id")
    revoke = actions.add_parser("revoke", help="revoke a key and end its sessions")
    revoke.add_argument("--key-id", required=True, type=int)


def run_owner_key(args: argparse.Namespace) -> int:
    """Run one action on one connection, committed when it succeeds."""
    settings = load_settings()
    peppers = Peppers(settings.token_hash_pepper, settings.token_hash_pepper_previous)
    try:
        conn = connect_once(settings)
    except DatabaseUnreachableError as exc:
        return _refuse(str(exc))
    with conn:
        if args.action == "create":
            return _create(conn, peppers, args.station_id)
        if args.action == "list":
            return _list(conn, args.station_id)
        return _revoke(conn, args.key_id)


def _create(conn: Connection, peppers: Peppers, station_id: str) -> int:
    try:
        plaintext, key = owner_keys.create_owner_key(conn, peppers, station_id)
    except LookupError as exc:
        return _refuse(str(exc))
    print(  # noqa: T201 — the CLI's interface
        f"owner key {key.id} for {key.station_id}, shown once; hand it over "
        "out of band:",
        file=sys.stderr,
    )
    print(plaintext)  # noqa: T201 — the key alone on stdout, for a pipe
    return 0


def _list(conn: Connection, station_id: str | None) -> int:
    for one in owner_keys.list_owner_keys(conn, station_id):
        state = "live" if one.revoked_at is None else f"revoked {one.revoked_at:%F}"
        line = f"{one.id}\t{one.station_id}\t{one.created_at:%F}\t{state}"
        print(line)  # noqa: T201 — the CLI's interface
    return 0


def _revoke(conn: Connection, key_id: int) -> int:
    if not owner_keys.revoke_owner_key(conn, key_id):
        return _refuse(f"no live key {key_id}")
    print(f"revoked owner key {key_id}; its sessions have ended")  # noqa: T201
    return 0


def _refuse(reason: str) -> int:
    print(f"meridian owner-key: {reason}", file=sys.stderr)  # noqa: T201
    return EXIT_FAILED
