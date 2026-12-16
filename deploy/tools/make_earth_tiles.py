"""Cut the dashboard's Earth into map tiles, from two pinned public-domain images.

    python deploy/tools/make_earth_tiles.py [--cache DIR] [--out DIR] [--check]

The map (D-408) draws the Earth from tiles this origin serves, so it asks no
other server for anything (the independence test). The tiles are made here and
committed under ``dashboard/public/assets/earth/`` (day) and ``earth-night/``
(night), where Vite copies them into the build's ``/assets/``, which the
platform already serves (D-081). They are small enough to commit, about 3 MB
for both, so a build needs no network and no tool.

The sources are NASA images, public domain, fetched from Wikimedia Commons'
copies (NASA's own image server does not answer reliably) and refused unless
their SHA-256 is the one pinned here:

- **Day:** NASA Earth Observatory, *Blue Marble: Land Surface, Shallow Water,
  and Shaded Topography* (2002), 8192 x 4096, no clouds.
- **Night:** NASA Earth Observatory, *Earth at Night* (2012), Suomi NPP VIIRS,
  13500 x 6750.

Each is equirectangular; the map is Web Mercator. Zoom ``z`` is a square
``256 * 2**z`` pixels a side: the image is scaled to that width, and each output
row takes the source row at its latitude, blended between the two nearest. Zooms
0 to 4: zoom 4 is 4096 pixels across, the most the day image holds, and the zoom
a fitted region opens at. Beyond it MapLibre stretches zoom 4, and the stations
and their rings, not the picture, are what the map is for.

``--check`` regenerates into a temporary directory and compares byte for byte
with ``--out``: the same sources and the same Pillow make the same JPEGs.

Exit status: 0 the tiles were written (or match, with ``--check``); 1 otherwise.
"""

from __future__ import annotations

import argparse
import filecmp
import hashlib
import math
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
TILE = 256
MAX_ZOOM = 4
QUALITY = 80
USER_AGENT = "meridian-earth-tiles/1.0"


@dataclass(frozen=True)
class Source:
    """One pinned image and the directory its tiles go to."""

    name: str
    url: str
    sha256: str
    directory: str


SOURCES = (
    Source(
        "day",
        "https://upload.wikimedia.org/wikipedia/commons/4/4d/Whole_world_-_land_and_oceans.jpg",
        "c55ba82eac6530bf5c907aae1a04afe7db412632d68bea31d3a4ad9fbe6283d3",
        "earth",
    ),
    Source(
        "night",
        "https://upload.wikimedia.org/wikipedia/commons/b/ba/The_earth_at_night.jpg",
        "43b8c6cb6fdab028cb24478e431022df2e01fc62b39e5a01be004d4130cc01f2",
        "earth-night",
    ),
)

OUT = REPO / "dashboard" / "public" / "assets"


def mercator_latitude(row: float, height: int) -> float:
    """The latitude, in degrees, ``row`` pixels down a Mercator square of ``height``."""
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * row / height))))


def source_row(out_row: int, size: int) -> float:
    """Where row ``out_row`` of a ``size`` square falls in a ``size x size/2`` plate.

    The plate is the equirectangular source scaled to ``size`` wide. Pixel
    centres on both sides: output row ``r`` covers ``[r, r + 1)``, so its centre
    is ``r + 0.5``, and a fractional answer lies between two rows.
    """
    latitude = mercator_latitude(out_row + 0.5, size)
    return (90 - latitude) / 180 * (size // 2) - 0.5


def tile_names(zoom: int) -> list[tuple[int, int]]:
    """Every ``(x, y)`` at ``zoom``, in the order they are written."""
    count = 2**zoom
    return [(x, y) for x in range(count) for y in range(count)]


def fetch(source: Source, cache: Path) -> Path:
    """The source image, downloaded once into ``cache``; refused if its hash differs."""
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / Path(source.url).name
    if not path.is_file():
        headers = {"User-Agent": USER_AGENT}
        request = urllib.request.Request(source.url, headers=headers)
        with urllib.request.urlopen(request, timeout=300) as response:
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != source.sha256:
        path.unlink()
        raise SystemExit(
            f"{source.name}: {path.name} is not the pinned image ({digest})"
        )
    return path


def mercator(plate: Image.Image, size: int) -> Image.Image:
    """``plate`` (equirectangular) as a Web Mercator square ``size`` pixels a side."""
    scaled = plate.resize((size, size // 2), Image.Resampling.LANCZOS)
    last = size // 2 - 1
    square = Image.new("RGB", (size, size))
    for out_row in range(size):
        exact = min(max(source_row(out_row, size), 0.0), float(last))
        upper = math.floor(exact)
        lower = min(upper + 1, last)
        weight = exact - upper
        row = Image.blend(
            scaled.crop((0, upper, size, upper + 1)),
            scaled.crop((0, lower, size, lower + 1)),
            weight,
        )
        square.paste(row, (0, out_row))
    return square


def write_tiles(image_path: Path, directory: Path) -> int:
    """Every tile of zooms 0 to MAX_ZOOM under ``directory``; returns bytes written."""
    Image.MAX_IMAGE_PIXELS = 13500 * 6750
    with Image.open(image_path) as opened:
        plate = opened.convert("RGB")
    written = 0
    for zoom in range(MAX_ZOOM + 1):
        square = mercator(plate, TILE * 2**zoom)
        for x, y in tile_names(zoom):
            path = directory / str(zoom) / str(x) / f"{y}.jpg"
            path.parent.mkdir(parents=True, exist_ok=True)
            tile = square.crop((x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE))
            tile.save(path, "JPEG", quality=QUALITY, optimize=True)
            written += path.stat().st_size
    return written


def same_tree(made: Path, committed: Path) -> list[str]:
    """The relative paths that differ between two tile trees, or are in only one."""
    names = {p.relative_to(made) for p in made.rglob("*.jpg")}
    names |= {p.relative_to(committed) for p in committed.rglob("*.jpg")}
    return sorted(
        str(name)
        for name in names
        if not (made / name).is_file()
        or not (committed / name).is_file()
        or not filecmp.cmp(made / name, committed / name, shallow=False)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cache = Path(tempfile.gettempdir()) / "meridian-earth"
    parser.add_argument("--cache", type=Path, default=cache)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="compare a fresh cut")
    args = parser.parse_args(argv)
    failed = False
    for source in SOURCES:
        image = fetch(source, args.cache)
        if args.check:
            with tempfile.TemporaryDirectory() as scratch:
                write_tiles(image, Path(scratch))
                differ = same_tree(Path(scratch), args.out / source.directory)
            for name in differ:
                print(f"{source.directory}/{name}: differs from a fresh cut")
            failed |= bool(differ)
            continue
        directory = args.out / source.directory
        written = write_tiles(image, directory)
        print(f"{source.name}: {written / 1e6:.2f} MB of tiles in {directory}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
