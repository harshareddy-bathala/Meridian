"""``meridian-register`` — admit this station to the network with an invite.

Reads the station's ``[profile]`` from the same file ``meridian-station`` runs
from, redeems the operator's invite over MSP, and writes the credentials into the
station's state directory. Argument handling, the decision of whether to send,
and the sentences an operator reads: the wire shape is
:mod:`meridian_client.registration`'s, and the files are
:mod:`meridian_client.credentials`'.

**Safe to run twice** (D-023, D-391). Each state of the state directory has one
answer, and none of them spends a second invite or makes a second station:

- credentials present: nothing is sent, and the command says who the station is,
  without needing the ``[profile]`` it registered with;
- no credentials, a registration key present: the key is sent again, so the
  platform recognises the retry of a registration whose answer was lost (D-023)
  or a station given a bound invite after losing its credentials (D-034);
- neither: a key is written first, then the request is sent (D-023);
- credentials unreadable: nothing is sent; registering would make a duplicate;
- ``--rotate``, credentials present: the existing key is sent with a bound
  invite, and the new token is kept only if the platform answers with the same
  ``station_id`` (D-034).

**The invite never travels on the command line**, where shell history and the
process list would keep it. It is read from a file, from standard input, or
from a prompt that does not echo.

Reference: docs/MSP-SPEC.md §3, §4.1; docs/DECISIONS.md D-023, D-024, D-034,
D-125, D-390, D-391.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import httpx

from meridian_client.credentials import (
    StationCredentials,
    load_credentials,
    restore_registration_key,
    save_credentials,
)
from meridian_client.registration import StationProfile, register
from meridian_client.station_config import (
    ConfigError,
    StationConfig,
    load_station_config,
)
from meridian_client.station_profile import load_station_profile
from meridian_client.transport import MspTransport, ProtocolError

__all__ = ["SYNTHETIC_RECEIVERS", "main"]

EXIT_FAILED = 1
"""Refused before sending, refused by the platform, or the platform unreachable."""

SYNTHETIC_RECEIVERS = frozenset({"simulated", "replay"})
"""Receivers that do not hear the sky. A station configured with one can only be
simulated, and the client refuses to run it otherwise (D-125), so registering it
as measured would spend an invite on a station that can never start."""


class RefusedError(ValueError):
    """A reason not to register, already written for an operator."""


@dataclass(frozen=True, slots=True)
class _Asked:
    config_path: Path
    invite_file: str | None
    rotate: bool


def build_parser() -> argparse.ArgumentParser:
    """The command's arguments. There is deliberately no ``--invite``."""
    parser = argparse.ArgumentParser(
        prog="meridian-register",
        description=(
            "Register this station with an operator's invite and write its "
            "credentials. Safe to run again: a registered station sends nothing."
        ),
    )
    parser.add_argument("--config", type=Path, required=True, help="station TOML file")
    parser.add_argument(
        "--invite-file",
        metavar="PATH",
        help="file holding the invite, or - for standard input; default: a prompt",
    )
    parser.add_argument(
        "--rotate",
        action="store_true",
        help=(
            "replace a revoked token, with an invite bound to this station "
            "(meridian invite create --for-station)"
        ),
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    http_transport: httpx.BaseTransport | None = None,
    stdin: TextIO | None = None,
) -> int:
    """Register, or say why not.

    Args:
        argv: The command line, without the program name.
        http_transport: Where the request goes. A test supplies one that reaches
            the platform in-process; a station leaves it to the network.
        stdin: Where ``--invite-file -`` and the prompt read from.

    Returns:
        ``0`` when the station is registered, now or already; ``EXIT_FAILED``
        with a sentence on stderr otherwise.
    """
    args = build_parser().parse_args(argv)
    asked = _Asked(args.config, args.invite_file, rotate=args.rotate)
    try:
        said = _register(asked, http_transport, stdin or sys.stdin)
    except (ConfigError, RefusedError, OSError) as exc:
        sys.stderr.write(f"meridian-register: {exc}\n")
        return EXIT_FAILED
    sys.stdout.write(said + "\n")
    return 0


def _register(
    asked: _Asked, http_transport: httpx.BaseTransport | None, stdin: TextIO
) -> str:
    """Decide whether to send, send, and keep what came back."""
    config = load_station_config(asked.config_path)
    paths = config.paths
    try:
        held = load_credentials(paths.credentials)
    except ValueError as exc:
        message = (
            f"{exc}. Nothing was sent: registering again would make a second "
            "station. Look at the file before moving it (docs/OPERATIONS.md § "
            "Failure recovery)"
        )
        raise RefusedError(message) from exc
    if held is not None and not asked.rotate:
        return (
            f"already registered as {held.station_id}"
            f"{' (simulated)' if held.simulated else ''}; nothing was sent"
        )
    if held is None and asked.rotate:
        message = (
            f"--rotate replaces the token of a registered station, and none is "
            f"registered in {paths.state_dir}; run without --rotate"
        )
        raise RefusedError(message)
    # A registered station answers before its profile is read: the profile
    # describes what to send, and it sends nothing (D-391).
    profile = load_station_profile(asked.config_path)
    _honest(config, profile)
    if held is not None and held.simulated != profile.simulated:
        message = (
            "the profile's simulated setting differs from the one this station "
            "registered with; a rotation keeps it (D-127)"
        )
        raise RefusedError(message)
    if held is not None:
        try:
            restore_registration_key(paths.registration_key, held.registration_key)
        except ValueError as exc:
            raise RefusedError(f"{exc}; nothing was sent") from exc
    invite = _invite(asked.invite_file, stdin)
    admitted = _send(config, profile, invite, http_transport)
    if held is not None and admitted.station_id != held.station_id:
        message = (
            f"the platform admitted a new station {admitted.station_id} instead of "
            f"rotating {held.station_id}: the invite was not bound to it. The "
            f"credentials were left as they were. An operator should revoke "
            f"{admitted.station_id} (meridian station revoke) and issue an invite "
            f"with --for-station {held.station_id}"
        )
        raise RefusedError(message)
    save_credentials(paths.credentials, admitted)
    verb = "rotated the token of" if held is not None else "registered as"
    return (
        f"{verb} {admitted.station_id}"
        f"{' (simulated)' if admitted.simulated else ''}; credentials are in "
        f"{paths.credentials}. Keep a copy of {paths.registration_key} somewhere "
        "safe: it is the one file that proves this is the same station"
    )


def _honest(config: StationConfig, profile: StationProfile) -> None:
    """Refuse a profile the configured receiver would contradict (D-125)."""
    synthetic = config.receiver.kind in SYNTHETIC_RECEIVERS
    if synthetic and not profile.simulated:
        message = (
            f"receiver.kind {config.receiver.kind!r} does not hear the sky, so this "
            "station can only register as simulated (profile.simulated = true, "
            "D-125)"
        )
        raise RefusedError(message)
    if profile.simulated and not synthetic:
        message = (
            f"receiver.kind {config.receiver.kind!r} hears the sky; a station that "
            "receives real signals registers as measured (D-125)"
        )
        raise RefusedError(message)


def _invite(source: str | None, stdin: TextIO) -> str:
    """The invite, from a file, standard input or a prompt, never ``argv``."""
    if source == "-":
        text = stdin.readline()
    elif source is not None:
        text = Path(source).read_text(encoding="utf-8")
    elif stdin.isatty():
        try:
            text = getpass.getpass("Invite: ", stream=sys.stderr)
        except EOFError:
            text = ""
    else:
        text = stdin.readline()
    invite = text.strip()
    if not invite:
        raise RefusedError("no invite was given; nothing was sent")
    return invite


def _send(
    config: StationConfig,
    profile: StationProfile,
    invite: str,
    http_transport: httpx.BaseTransport | None,
) -> StationCredentials:
    """One registration, retried by the transport; safe because of the key."""
    try:
        with MspTransport(config.base_url, http_transport=http_transport) as transport:
            return register(
                transport,
                profile,
                invite_token=invite,
                registration_key_path=config.paths.registration_key,
            )
    except ProtocolError as exc:
        message = f"the platform refused the registration: {exc}"
        if exc.code == "invalid_invite":
            message += (
                ". The invite was never valid, was used by another station, or "
                "does not belong to this station's key (MSP §3)"
            )
        raise RefusedError(message) from exc
    except httpx.HTTPError as exc:
        message = (
            f"{config.base_url} could not be reached: {exc}. Running the same "
            "command again is safe: the platform recognises this station's key "
            "(D-023)"
        )
        raise RefusedError(message) from exc


if __name__ == "__main__":
    sys.exit(main())
