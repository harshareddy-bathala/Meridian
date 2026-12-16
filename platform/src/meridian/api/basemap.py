"""Serving the map's vector basemap from the platform's own origin (D-408).

``deploy/tools/fetch_basemap.py`` installs a pinned OpenStreetMap extract and the
fonts its labels are drawn in under ``data/basemap/``, which compose mounts
read-only at ``/basemap``. This serves that directory at ``/basemap/``, and only
when ``manifest.json`` is there: the tool writes it last, so a half-installed
basemap is never served, and the dashboard asks for the manifest to learn
whether to draw borders and names at all.

A static mount, like the dashboard's assets: Starlette answers ``Range``
requests, which is how the map reads tiles out of one PMTiles file without
fetching all of it. The content-security policy and the other headers reach
these responses as they reach every other (D-208). Nothing here is about a
station or a reader: the files are the same for everyone.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

__all__ = ["BASEMAP_DIR_ENV", "basemap_directory", "mount_basemap"]

_log = logging.getLogger(__name__)

BASEMAP_DIR_ENV = "BASEMAP_DIR"
"""Where the basemap is mounted in the container; read when the app is built."""

MANIFEST = "manifest.json"


def basemap_directory() -> Path | None:
    """The directory named by the environment, or ``None`` if unset."""
    configured = os.environ.get(BASEMAP_DIR_ENV, "").strip()
    return Path(configured) if configured else None


def mount_basemap(app: FastAPI, directory: Path | None) -> bool:
    """Serve ``directory`` at ``/basemap`` when it holds an installed basemap.

    Returns whether anything was mounted. Without one the platform starts as
    before, and ``/basemap/manifest.json`` is a ``not_found`` like any other
    unknown path, which the dashboard reads as "no basemap installed".
    """
    if directory is None:
        return False
    if not (directory / MANIFEST).is_file():
        _log.info(
            "no basemap installed at %s; the map draws the Earth alone", directory
        )
        return False
    app.mount("/basemap", StaticFiles(directory=directory), name="basemap")
    return True
