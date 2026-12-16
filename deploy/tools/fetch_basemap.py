"""Install the dashboard's vector basemap into data/basemap, every input pinned.

    python deploy/tools/fetch_basemap.py [--out DIR] [--cache DIR] [--world FILE]
    python deploy/tools/fetch_basemap.py --check [--out DIR]

The map (D-408) draws borders and place names over the Earth from files this
platform serves: a Protomaps world extract of OpenStreetMap to zoom 6, and the
fonts its labels are drawn in. Neither is in the repository (about 63 MB), so
this writes them where the platform reads them, ``data/basemap/`` beside
``data/published/``, which compose mounts read-only into the api at
``/basemap``. Once installed, nothing is fetched again: the map works with every
network down (the independence test).

Every input is pinned and checked before a byte is written:

- **The pmtiles tool** 1.31.2 for this machine (x86_64 or arm64), by the SHA-256
  GitHub records for the release asset. It cuts the extract and is not installed
  anywhere.
- **The extract** of Protomaps' daily build ``BUILD`` to ``MAX_ZOOM``, by its
  SHA-256: the same build and zoom always cut the same bytes. Protomaps keeps
  about two months of builds; after that, ``--world`` installs a kept copy of
  the extract (from a backup, or another machine) against the same hash, and
  moving to a newer build is a change to the three pins below.
- **The fonts**, Noto Sans in four stacks, from ``protomaps/basemaps-assets`` at
  a pinned commit, by a digest over each font file's path and content, which
  holds however GitHub packs the archive. A font that is a link in the archive
  is written as a copy of its target; nothing outside ``fonts/`` is read.

``manifest.json`` is written last and says what is installed; the platform
serves ``/basemap/`` only when it exists. ``--check`` verifies an installed
directory against the pins, offline.

Exit status: 0 installed (or verified, with ``--check``); 1 otherwise.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import posixpath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "basemap"
USER_AGENT = "meridian-basemap/1.0"

PMTILES_VERSION = "1.31.2"
PMTILES_ASSETS = {
    "x86_64": (
        "go-pmtiles_1.31.2_Linux_x86_64.tar.gz",
        "3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f",
    ),
    "aarch64": (
        "go-pmtiles_1.31.2_Linux_arm64.tar.gz",
        "f8bd47e7ea866863489cad588fbaf2f31f42e5821f7a03f009b3769f05801cb1",
    ),
}
PMTILES_URL = (
    "https://github.com/protomaps/go-pmtiles/releases/download/v{version}/{name}"
)

BUILD = "20261215"
BUILD_URL = f"https://build.protomaps.com/{BUILD}.pmtiles"
MAX_ZOOM = 6
WORLD_SHA256 = "375198e5568b70ff781d1164049772640cb790d6e46d59941f3830a6f02c0e97"

ASSETS_COMMIT = "028c18f713baecad011301ff7a69acc39bcc2ae7"
ASSETS_URL = (
    f"https://github.com/protomaps/basemaps-assets/archive/{ASSETS_COMMIT}.tar.gz"
)
FONTS_DIGEST = "be96175ae629ee41102b5aee481473306d8ca743f27d90ca6631af18d14f30a0"
FONT_STACKS = (
    "Noto Sans Regular",
    "Noto Sans Medium",
    "Noto Sans Italic",
    "Noto Sans Devanagari Regular v1",
)

MANIFEST_SCHEMA = "basemap-1"
ATTRIBUTION = "© OpenStreetMap contributors · Protomaps"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, timeout: int = 600) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return bytes(response.read())


def fonts_digest(fonts: dict[str, bytes]) -> str:
    """One digest for a set of fonts: each path and its content's hash, in order."""
    lines = "".join(f"{path}\0{sha256(fonts[path])}\n" for path in sorted(fonts))
    return sha256(lines.encode())


def read_fonts(archive: bytes) -> dict[str, bytes]:
    """Every file under ``fonts/`` in the assets archive, links resolved to copies.

    Paths are relative to ``fonts/``. A link whose target is not a regular font
    file in the same archive is refused, as is any path that leaves ``fonts/``.
    """
    files: dict[str, bytes] = {}
    links: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            parts = member.name.split("/", 2)
            if len(parts) < 3 or parts[1] != "fonts" or member.isdir():
                continue
            path = parts[2]
            if path.startswith("/") or ".." in path.split("/"):
                raise SystemExit(f"fonts: refused path {member.name!r}")
            if member.issym():
                links[path] = posixpath.normpath(
                    posixpath.join(posixpath.dirname(path), member.linkname)
                )
            elif member.isfile():
                extracted = tar.extractfile(member)
                assert extracted is not None
                files[path] = extracted.read()
            else:
                raise SystemExit(f"fonts: refused member {member.name!r}")
    for path, target in links.items():
        if target not in files:
            raise SystemExit(
                f"fonts: link {path!r} points outside the fonts ({target!r})"
            )
        files[path] = files[target]
    return files


def fetch_fonts(cache: Path) -> dict[str, bytes]:
    """The pinned fonts, from the cache or GitHub, refused unless they match."""
    archive_path = cache / f"basemaps-assets-{ASSETS_COMMIT}.tar.gz"
    if not archive_path.is_file():
        archive_path.write_bytes(download(ASSETS_URL))
    fonts = read_fonts(archive_path.read_bytes())
    digest = fonts_digest(fonts)
    if digest != FONTS_DIGEST:
        archive_path.unlink()
        raise SystemExit(f"fonts: digest {digest} is not the pinned {FONTS_DIGEST}")
    return fonts


def pmtiles_binary(cache: Path) -> Path:
    """The pinned pmtiles tool for this machine, unpacked into the cache."""
    machine = platform.machine()
    if machine not in PMTILES_ASSETS:
        raise SystemExit(f"pmtiles: no pinned build for {machine}; use --world FILE")
    name, digest = PMTILES_ASSETS[machine]
    binary = cache / f"pmtiles-{PMTILES_VERSION}-{machine}"
    if binary.is_file():
        return binary
    archive = download(PMTILES_URL.format(version=PMTILES_VERSION, name=name))
    if sha256(archive) != digest:
        raise SystemExit(f"pmtiles: {name} is not the pinned release asset")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        member = tar.getmember("pmtiles")
        extracted = tar.extractfile(member)
        assert extracted is not None
        binary.write_bytes(extracted.read())
    binary.chmod(0o755)
    return binary


def cut_world(cache: Path, world: Path | None) -> Path:
    """The pinned extract: a kept copy when given, else cut from the pinned build."""
    if world is None:
        world = cache / f"world-{BUILD}-z{MAX_ZOOM}.pmtiles"
        if not world.is_file():
            binary = pmtiles_binary(cache)
            partial = world.with_suffix(".partial")
            command = [
                str(binary),
                "extract",
                BUILD_URL,
                str(partial),
                f"--maxzoom={MAX_ZOOM}",
            ]
            subprocess.run(command, check=True)
            partial.replace(world)
    digest = sha256(world.read_bytes())
    if digest != WORLD_SHA256:
        raise SystemExit(
            f"world: {world} has SHA-256 {digest}, not the pinned {WORLD_SHA256}"
        )
    return world


def manifest() -> dict[str, object]:
    return {
        "schema": MANIFEST_SCHEMA,
        "build": BUILD,
        "max_zoom": MAX_ZOOM,
        "world_sha256": WORLD_SHA256,
        "fonts_commit": ASSETS_COMMIT,
        "fonts_digest": FONTS_DIGEST,
        "font_stacks": list(FONT_STACKS),
        "attribution": ATTRIBUTION,
    }


def write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_bytes(data)
    partial.replace(path)


def install(out: Path, world: Path, fonts: dict[str, bytes]) -> None:
    """Into ``out`` in place, the manifest last: compose binds the directory itself,
    so it is filled, never swapped for a new one the api would not see."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").unlink(missing_ok=True)
    partial = out / "world.pmtiles.partial"
    shutil.copyfile(world, partial)
    partial.replace(out / "world.pmtiles")
    for path, data in fonts.items():
        write_atomically(out / "fonts" / path, data)
    text = json.dumps(manifest(), indent=2, ensure_ascii=False) + "\n"
    write_atomically(out / "manifest.json", text.encode())


def check(out: Path) -> list[str]:
    """What is wrong with an installed basemap against the pins; empty when nothing."""
    problems = []
    manifest_path = out / "manifest.json"
    if not manifest_path.is_file():
        return [f"{manifest_path}: missing"]
    if json.loads(manifest_path.read_text()) != manifest():
        problems.append("manifest.json: not this tool's pins")
    world = out / "world.pmtiles"
    if not world.is_file() or sha256(world.read_bytes()) != WORLD_SHA256:
        problems.append("world.pmtiles: missing or not the pinned extract")
    root = out / "fonts"
    fonts = {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }
    if fonts_digest(fonts) != FONTS_DIGEST:
        problems.append("fonts: not the pinned set")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    cache = Path(tempfile.gettempdir()) / "meridian-basemap"
    parser.add_argument("--cache", type=Path, default=cache)
    parser.add_argument("--world", type=Path, help="a kept copy of the pinned extract")
    parser.add_argument("--check", action="store_true", help="verify --out, offline")
    args = parser.parse_args(argv)
    if args.check:
        problems = check(args.out)
        for problem in problems:
            print(problem)
        if not problems:
            print(f"basemap {BUILD} to zoom {MAX_ZOOM} verified in {args.out}")
        return 1 if problems else 0
    args.cache.mkdir(parents=True, exist_ok=True)
    fonts = fetch_fonts(args.cache)
    world = cut_world(args.cache, args.world)
    install(args.out, world, fonts)
    size = (world.stat().st_size + sum(len(data) for data in fonts.values())) / 1e6
    print(f"basemap {BUILD} to zoom {MAX_ZOOM} installed in {args.out}: {size:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
