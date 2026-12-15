"""Reading what was published: the index, a scene's manifest, and its files.

Split from :mod:`.publish`, which writes them and re-exports these readers, so
that every caller keeps one place to import from. A manifest is checked
against the name it is published under before it is parsed, as the API checks
it (D-376), and a file against the digest and size its manifest states.

Stdlib only: reading records decodes no picture.

Reference: docs/DECISIONS.md D-375, D-376.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from meridian_ingest.imagery.model import (
    ImageryIndex,
    ImageryManifest,
    MalformedImageryError,
)
from meridian_ingest.imagery.model_checks import HASH12

__all__ = [
    "INDEX_NAME",
    "MANIFEST_NAME",
    "damaged_files",
    "read_index",
    "read_manifest",
]

INDEX_NAME = "index.json"
MANIFEST_NAME = "manifest.json"


def read_index(root: Path) -> ImageryIndex:
    """The index, or an empty one when nothing has been published.

    Raises:
        MalformedImageryError: The file is there and cannot be read whole. It
            is never replaced on a guess: a publish stops instead.
    """
    path = root / INDEX_NAME
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return ImageryIndex(scenes=())
    try:
        return ImageryIndex.from_json(json.loads(raw))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"{path} is not JSON: {exc}"
        raise MalformedImageryError(message) from exc


def read_manifest(root: Path, name: str) -> ImageryManifest:
    """The manifest of the scene published as ``name``.

    Its bytes are checked against ``name`` before they are parsed, as the API
    checks them (D-376): a manifest edited only in its whitespace would parse
    to the same record, and the API would still refuse it.

    Raises:
        MalformedImageryError: ``name`` is not a scene's name, nothing is
            there, its bytes do not hash to ``name``, or it breaks a rule.
    """
    if not HASH12.match(name):
        message = f"{name!r} is not a scene's name: twelve lower-case hex digits"
        raise MalformedImageryError(message)
    path = root / name / MANIFEST_NAME
    try:
        raw = path.read_bytes()
    except OSError as exc:
        message = f"{path} could not be read: {exc}"
        raise MalformedImageryError(message) from exc
    if hashlib.sha256(raw).hexdigest()[:12] != name:
        message = (
            f"{path} does not hash to {name}: it was changed after it was published"
        )
        raise MalformedImageryError(message)
    try:
        stored = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"{path} could not be read: {exc}"
        raise MalformedImageryError(message) from exc
    return ImageryManifest.from_json(stored)


def damaged_files(root: Path, name: str, manifest: ImageryManifest) -> tuple[str, ...]:
    """The files of a published scene that no longer match its manifest."""
    damaged = []
    for one in manifest.files:
        path = root / name / one.path
        try:
            data = path.read_bytes()
        except OSError:
            damaged.append(one.path)
            continue
        if (
            len(data) != one.size_bytes
            or hashlib.sha256(data).hexdigest() != one.sha256
        ):
            damaged.append(one.path)
    return tuple(damaged)
