"""The map's basemap, served by the platform from its own origin (D-408).

A stand-in installation is written to a temporary directory: the tests are
about what the platform serves and when, not about the extract, which
``deploy/tools/fetch_basemap.py --check`` verifies.

Marked ``msp_conformance`` by the directory hook in ``tests/conftest.py``.

Reference: docs/DECISIONS.md D-081, D-208, D-408.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from meridian.api.app import create_app
from meridian.api.basemap import BASEMAP_DIR_ENV

WORLD = bytes(range(256)) * 4
GLYPHS = b"\x0a\x00glyphs"


def _install(directory: Path, *, manifest: bool = True) -> None:
    (directory / "fonts" / "Noto Sans Regular").mkdir(parents=True)
    (directory / "world.pmtiles").write_bytes(WORLD)
    (directory / "fonts" / "Noto Sans Regular" / "0-255.pbf").write_bytes(GLYPHS)
    if manifest:
        (directory / "manifest.json").write_text('{"schema": "basemap-1"}\n')


def _client(
    monkeypatch: pytest.MonkeyPatch, directory: Path | None
) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", "postgresql://meridian:meridian@127.0.0.1:1/x")
    if directory is None:
        monkeypatch.delenv(BASEMAP_DIR_ENV, raising=False)
    else:
        monkeypatch.setenv(BASEMAP_DIR_ENV, str(directory))
    with TestClient(create_app(), raise_server_exceptions=False) as started:
        yield started


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    _install(tmp_path)
    yield from _client(monkeypatch, tmp_path)


def test_the_manifest_says_a_basemap_is_installed(client: TestClient) -> None:
    response = client.get("/basemap/manifest.json")

    assert response.status_code == 200
    assert response.json() == {"schema": "basemap-1"}


def test_the_extract_is_read_by_range(client: TestClient) -> None:
    """How the map reads one tile out of one file: a byte range, answered 206."""
    response = client.get("/basemap/world.pmtiles", headers={"Range": "bytes=16-31"})

    assert response.status_code == 206
    assert response.content == WORLD[16:32]
    assert response.headers["content-range"] == f"bytes 16-31/{len(WORLD)}"


def test_a_font_stack_s_name_has_spaces_in_it(client: TestClient) -> None:
    response = client.get("/basemap/fonts/Noto%20Sans%20Regular/0-255.pbf")

    assert response.status_code == 200
    assert response.content == GLYPHS


def test_the_files_carry_the_origin_s_headers(client: TestClient) -> None:
    response = client.get("/basemap/manifest.json")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert not any(name.startswith("access-control-") for name in response.headers)


def test_nothing_outside_the_directory_is_served(client: TestClient) -> None:
    for path in ("/basemap/../pyproject.toml", "/basemap/%2e%2e/pyproject.toml"):
        assert client.get(path).status_code == 404, path


def test_a_half_installed_basemap_is_not_served(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The tool writes the manifest last; until it is there, nothing is served."""
    _install(tmp_path, manifest=False)
    for started in _client(monkeypatch, tmp_path):
        assert started.get("/basemap/world.pmtiles").status_code == 404
        assert started.get("/basemap/manifest.json").status_code == 404


def test_without_a_basemap_the_platform_answers_as_before(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for started in _client(monkeypatch, None):
        response = started.get("/basemap/manifest.json")
        assert response.status_code == 404
        assert response.json()["error"] == "not_found"
