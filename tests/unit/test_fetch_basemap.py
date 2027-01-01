"""The basemap installer's checks (D-408), on synthetic archives, offline.

What a download would bring is pinned in ``deploy/tools/fetch_basemap.py``; here
the rules around it are checked: a font archive's links become copies and may
not leave ``fonts/``, the fonts' digest depends on what they are and not on the
archive's order, and ``--check`` notices an installation that is not the pinned
one.
"""

from __future__ import annotations

import importlib.util
import io
import sys
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

TOOL = Path(__file__).resolve().parents[2] / "deploy/tools/fetch_basemap.py"
TOP = "basemaps-assets-abc"


@pytest.fixture(scope="module")
def tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fetch_basemap", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def archive(files: dict[str, bytes], links: dict[str, str] | None = None) -> bytes:
    """A tar.gz shaped like GitHub's: one top directory, then the repository."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tar.addfile(info)
    return buffer.getvalue()


def test_only_fonts_are_read_and_links_become_copies(tool: ModuleType) -> None:
    fonts = tool.read_fonts(
        archive(
            {"README.md": b"x", "fonts/A/0-255.pbf": b"a", "fonts/OFL.txt": b"ofl"},
            {"fonts/B/0-255.pbf": "../A/0-255.pbf"},
        )
    )

    assert fonts == {"A/0-255.pbf": b"a", "B/0-255.pbf": b"a", "OFL.txt": b"ofl"}


def test_a_link_out_of_the_fonts_is_refused(tool: ModuleType) -> None:
    bad = archive({"fonts/A/0-255.pbf": b"a"}, {"fonts/B/0-255.pbf": "../../README.md"})

    with pytest.raises(SystemExit, match="outside the fonts"):
        tool.read_fonts(bad)


def test_a_path_that_climbs_is_refused(tool: ModuleType) -> None:
    with pytest.raises(SystemExit, match="refused path"):
        tool.read_fonts(archive({"fonts/../../etc/x": b"x"}))


def test_the_fonts_digest_is_of_content_not_order(tool: ModuleType) -> None:
    one = {"A/0-255.pbf": b"a", "B/0-255.pbf": b"b"}
    other = {"B/0-255.pbf": b"b", "A/0-255.pbf": b"a"}

    assert tool.fonts_digest(one) == tool.fonts_digest(other)
    assert tool.fonts_digest(one) != tool.fonts_digest({**one, "B/0-255.pbf": b"c"})


def test_check_passes_an_install_and_notices_a_change(
    tool: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fonts = {"A/0-255.pbf": b"a"}
    world = tmp_path / "world.pmtiles"
    world.write_bytes(b"world")
    monkeypatch.setattr(tool, "WORLD_SHA256", tool.sha256(b"world"))
    monkeypatch.setattr(tool, "FONTS_DIGEST", tool.fonts_digest(fonts))
    out = tmp_path / "basemap"

    tool.install(out, world, fonts)
    assert tool.check(out) == []

    (out / "fonts" / "A" / "0-255.pbf").write_bytes(b"changed")
    assert tool.check(out) == ["fonts: not the pinned set"]


def test_check_says_when_nothing_is_installed(tool: ModuleType, tmp_path: Path) -> None:
    assert tool.check(tmp_path) == [f"{tmp_path / 'manifest.json'}: missing"]


def test_every_pin_is_a_sha_256(tool: ModuleType) -> None:
    pins = [tool.WORLD_SHA256, tool.FONTS_DIGEST]
    pins += [digest for _, digest in tool.PMTILES_ASSETS.values()]
    for pin in pins:
        assert len(pin) == 64
        assert int(pin, 16) >= 0
