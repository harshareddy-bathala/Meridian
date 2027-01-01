"""The Earth tiles the dashboard's map draws (D-408).

The projection arithmetic of ``deploy/tools/make_earth_tiles.py``, checked
against Web Mercator's known values, and the committed tiles checked for being
all there, at the zooms the map's style asks for. Cutting them again needs the
two source images, which is ``make_earth_tiles.py --check``'s job, not a unit
test's: this suite runs with no network.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]
TOOL = REPO / "deploy/tools/make_earth_tiles.py"
TILES = REPO / "dashboard/public/assets"
STYLE = REPO / "dashboard/src/map/mapStyle.ts"
NIGHT = REPO / "dashboard/src/map/nightTiles.ts"


@pytest.fixture(scope="module")
def tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_earth_tiles", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered first, as an import would: its dataclass looks its module up.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_mercator_reaches_85_degrees_at_its_edges_and_0_at_its_middle(
    tool: ModuleType,
) -> None:
    assert tool.mercator_latitude(0, 512) == pytest.approx(85.0511, abs=1e-4)
    assert tool.mercator_latitude(256, 512) == pytest.approx(0.0, abs=1e-9)
    assert tool.mercator_latitude(512, 512) == pytest.approx(-85.0511, abs=1e-4)


def test_near_the_equator_a_row_is_the_plate_s_row(tool: ModuleType) -> None:
    """Mercator is true to scale at the equator, so the two grids agree there."""
    size = 4096
    middle = size // 2
    assert tool.source_row(middle, size) == pytest.approx(size // 4, abs=0.01)


def test_towards_the_poles_rows_crowd_together_in_the_plate(tool: ModuleType) -> None:
    """Mercator stretches high latitudes, so each output row moves less of the plate."""
    size = 1024
    near_equator = tool.source_row(513, size) - tool.source_row(512, size)
    near_pole = tool.source_row(11, size) - tool.source_row(10, size)
    assert 0 < near_pole < near_equator


def test_a_zoom_has_four_times_the_tiles_of_the_one_above(tool: ModuleType) -> None:
    assert [len(tool.tile_names(z)) for z in range(4)] == [1, 4, 16, 64]


def test_every_source_is_pinned_by_its_hash(tool: ModuleType) -> None:
    for source in tool.SOURCES:
        assert re.fullmatch(r"[0-9a-f]{64}", source.sha256), source.name
        assert source.url.startswith("https://")


def test_every_tile_the_style_can_ask_for_is_committed(tool: ModuleType) -> None:
    """Zooms 0 to the style's deepest, day and night, every tile, and nothing else."""
    deepest = re.search(r"EARTH_MAX_ZOOM = (\d+);", STYLE.read_text())
    assert deepest is not None
    assert int(deepest.group(1)) == tool.MAX_ZOOM
    style = STYLE.read_text()
    assert 'EARTH_TILES = "/assets/earth/{z}/{x}/{y}.jpg"' in style
    night = NIGHT.read_text(encoding="utf-8")
    assert 'EARTH_NIGHT_TILES = "/assets/earth-night/{z}/{x}/{y}.jpg"' in night
    for source in tool.SOURCES:
        root = TILES / source.directory
        expected = {
            f"{z}/{x}/{y}.jpg"
            for z in range(tool.MAX_ZOOM + 1)
            for x, y in tool.tile_names(z)
        }
        found = {
            str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()
        }
        assert found == expected, source.directory


def test_the_tiles_stay_small_enough_to_commit(tool: ModuleType) -> None:
    """D-408's budget: 4 MB for both, so the repository and the image stay light."""
    total = sum(
        path.stat().st_size
        for source in tool.SOURCES
        for path in (TILES / source.directory).rglob("*.jpg")
    )
    assert total <= 4_000_000
