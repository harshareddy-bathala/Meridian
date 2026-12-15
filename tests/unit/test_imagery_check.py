"""The imagery browser check walks every published scene, page after page.

``deploy/tools/imagery_check.py`` drives a browser, which no unit test runs;
what is tested here is the listing it walks, read from a fixture server, so a
scene or an area on the listing's second page is never skipped.
"""

from __future__ import annotations

import importlib.util
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import ClassVar
from urllib.parse import parse_qs, urlsplit

import pytest

TOOL = Path(__file__).resolve().parents[2] / "deploy" / "tools" / "imagery_check.py"


@pytest.fixture(scope="module")
def check() -> ModuleType:
    spec = importlib.util.spec_from_file_location("imagery_check", TOOL)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Listing(BaseHTTPRequestHandler):
    pages: ClassVar[dict[str | None, dict[str, object]]] = {}
    asked: ClassVar[list[str]] = []

    def do_GET(self) -> None:
        self.asked.append(self.path)
        cursor = parse_qs(urlsplit(self.path).query).get("cursor", [None])[0]
        body = json.dumps(self.pages[cursor]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        del args


@pytest.fixture
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Listing)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def _page(items: list[tuple[str, int]], cursor: str | None) -> dict[str, object]:
    return {
        "status": "computed",
        "items": [{"hash": name, "area_id": area} for name, area in items],
        "next_cursor": cursor,
    }


def test_a_scene_and_an_area_on_the_second_page_are_walked(
    check: ModuleType, server: str
) -> None:
    _Listing.asked.clear()
    _Listing.pages = {
        None: _page([("0123456789ab", 1)], "two"),
        "two": _page([("ba9876543210", 4)], None),
    }

    walked = list(check.fragments(server))

    assert len(_Listing.asked) == 2
    assert "#/imagery/ba9876543210" in walked
    assert "#/areas/4" in walked
    assert walked[0] == "#/imagery"
    assert walked[-1] == "#/live"


def test_a_listing_that_never_ends_is_refused(check: ModuleType, server: str) -> None:
    _Listing.pages = {None: _page([], "loop"), "loop": _page([], "loop")}

    with pytest.raises(SystemExit, match="runs past"):
        check.listed(server, pages=3)
