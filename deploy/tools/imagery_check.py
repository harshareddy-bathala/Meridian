r"""Check published imagery in a browser, through the front, as a reader meets it.

    npm pack axe-core@4.10.3 && tar xzf axe-core-4.10.3.tgz package/axe.min.js
    uvx --with playwright python deploy/tools/imagery_check.py \\
        --base http://localhost:8080 --axe package/axe.min.js [--chromium PATH]

Stage 38's gate asks for scenes a reader can see and use, on a stack serving
live imagery rather than the demonstration's one simulated scene, which
``demo_rehearsal.py`` covers. This walks the Imagery page, the viewer of every
scene ``/api/v1/imagery`` lists, the page of every area those scenes are of, and
the Live page. Each page is opened at 360 and 1280 px, in the light theme and
the dark, and the tool checks:

1. **No console error and no content-security-policy violation** (D-208), in a
   context that keeps the platform's policy in force.
2. **No WCAG 2.2 AA violation**, by axe-core's ``wcag2a``, ``wcag2aa``,
   ``wcag21a``, ``wcag21aa`` and ``wcag22aa`` rules. axe is injected into a
   second context that sets the policy aside, which is why the first context
   exists: the policy is checked where it applies, and accessibility where axe
   can run.
3. **No sideways scroll**, at either width.
4. **Every viewer draws its picture and offers its five downloads** (D-377).

axe-core is not vendored: ``--axe`` names a copy, fetched as above, so the
version measured is the one written in the command. Playwright is not a
dependency of any distribution either; ``uvx --with playwright`` brings it.

Nothing here writes, and nothing stops the api. The outage half of the gate is
the refresh with every source unreachable (``OPERATIONS.md`` § Imagery).

Exit status: 0 every check passed; 1 one failed, or the check could not run.

Reference: docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md Stage 38's completion gate;
docs/DECISIONS.md D-208, D-377, D-379.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

WIDTHS = (360, 1280)
SCHEMES = ("light", "dark")
AXE_TAGS = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa")
DOWNLOADS = 5
"""The GeoTIFF, the PNG, its world file, the display picture and the manifest."""

SETTLE_MS = 800
CSP_LISTENER = (
    "window.__csp = [];"
    "document.addEventListener('securitypolicyviolation',"
    " e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));"
)
DRAWN = (
    "[...document.querySelectorAll('main img')]"
    ".filter(i => i.complete && i.naturalWidth > 0).length"
)
WIDE = "document.documentElement.scrollWidth > window.innerWidth + 1"
AXE_RUN = (
    "async tags => (await axe.run(document, {runOnly: {type: 'tag', values: tags}}))"
    ".violations.map(v =>"
    " v.id + ' x' + v.nodes.length + ' ' + (v.nodes[0]?.target || ''))"
)


class Verdict:
    """Every check, printed as it is made, and the count at the end."""

    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0

    def check(self, ok: bool, what: str, detail: object = "") -> None:
        if ok:
            self.passed += 1
            print(f"  ok    {what}", flush=True)
        else:
            self.failed += 1
            print(f"  FAIL  {what}: {detail}", flush=True)


def listed(base: str, pages: int = 25) -> list[dict[str, Any]]:
    """Every published scene, following ``next_cursor`` as the changes page does."""
    items: list[dict[str, Any]] = []
    url: str | None = f"{base}/api/v1/imagery?limit=200"
    for _ in range(pages):
        if url is None:
            return items
        with urllib.request.urlopen(url, timeout=30) as answer:
            page = json.load(answer)
        items.extend(page.get("items", []))
        cursor = page.get("next_cursor")
        query = urllib.parse.urlencode({"limit": 200, "cursor": cursor})
        url = f"{base}/api/v1/imagery?{query}" if cursor else None
    if url is not None:
        raise SystemExit(f"imagery_check: the listing runs past {pages} pages")
    return items


def fragments(base: str) -> Iterator[str]:
    """The gallery, each listed scene, each of their areas, and Live."""
    items = listed(base)
    if not items:
        raise SystemExit(
            "imagery_check: /api/v1/imagery lists no scene; publish one first"
        )
    yield "#/imagery"
    for item in items:
        yield f"#/imagery/{item['hash']}"
    for area in sorted({item["area_id"] for item in items}):
        yield f"#/areas/{area}"
    yield "#/live"


def opened(context: Any, url: str, *, listen: bool) -> tuple[Any, list[str]]:
    """A page at ``url``, settled, and the console errors it raised."""
    page = context.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    if listen:
        page.add_init_script(CSP_LISTENER)
    page.goto(url)
    # Not "networkidle": the live stream (D-410) is one request that never ends.
    page.locator("main h2, main h3").first.wait_for()
    page.wait_for_timeout(SETTLE_MS)
    return page, errors


def themed(browser: Any, scheme: str, **options: Any) -> Any:
    """A context whose reader has chosen ``scheme`` with the switch (D-409)."""
    context = browser.new_context(**options)
    context.add_init_script(f"localStorage.setItem('meridian-theme', '{scheme}')")
    return context


def walk(browser: Any, base: str, axe: str, pages: list[str], verdict: Verdict) -> None:
    for scheme in SCHEMES:
        for width in WIDTHS:
            size = {"width": width, "height": 900}
            plain = themed(browser, scheme, viewport=size)
            loose = themed(browser, scheme, viewport=size, bypass_csp=True)
            for fragment in pages:
                tag = f"{fragment} {width}px {scheme}"
                page, errors = opened(plain, f"{base}/{fragment}", listen=True)
                csp = page.evaluate("window.__csp")
                worn = page.evaluate("document.documentElement.dataset.theme")
                verdict.check(worn == scheme, f"{tag}: wears the theme", worn)
                verdict.check(not errors, f"{tag}: no console error", errors[:2])
                verdict.check(not csp, f"{tag}: no CSP violation", csp[:2])
                verdict.check(not page.evaluate(WIDE), f"{tag}: no sideways scroll")
                if fragment.startswith("#/imagery/"):
                    drawn = page.evaluate(DRAWN)
                    links = page.locator(".downloads a[download]").count()
                    verdict.check(
                        drawn > 0, f"{tag}: the viewer draws its picture", drawn
                    )
                    verdict.check(
                        links == DOWNLOADS, f"{tag}: {DOWNLOADS} downloads", links
                    )
                page.close()

                page, _ = opened(loose, f"{base}/{fragment}", listen=False)
                page.add_script_tag(content=axe)
                found = page.evaluate(AXE_RUN, list(AXE_TAGS))
                verdict.check(not found, f"{tag}: axe WCAG 2.2 AA", found)
                page.close()
            plain.close()
            loose.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--base", default="http://localhost:8080", help="the front's address"
    )
    parser.add_argument("--axe", type=Path, required=True, help="a copy of axe.min.js")
    parser.add_argument(
        "--chromium", help="a browser binary, in place of Playwright's own"
    )
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    axe = args.axe.read_text(encoding="utf-8")

    from playwright.sync_api import sync_playwright  # noqa: PLC0415 — only this tool needs it

    pages = list(fragments(base))
    verdict = Verdict()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium)
        try:
            walk(browser, base, axe, pages, verdict)
        finally:
            browser.close()
    total = verdict.passed + verdict.failed
    print(f"{verdict.passed} of {total} checks passed, {verdict.failed} failed")
    return 1 if verdict.failed else 0


if __name__ == "__main__":
    sys.exit(main())
