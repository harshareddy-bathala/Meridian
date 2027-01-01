"""Why the security check may pass over one Pillow advisory.

GHSA-rr9w-vmjp-9cg9 is a crash in ``PIL.ImageMath``, and no Pillow release fixes
it yet. ``.github/workflows/security.yml`` passes over that one advisory because
nothing here uses the module. This test is what keeps that true, and it goes
when the exception does.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADVISORY = "GHSA-rr9w-vmjp-9cg9"
_USE = re.compile(r"\bImageMath\b")


def _uses(paths: list[Path]) -> list[str]:
    """Each Python file but this one that names the module."""
    return [
        str(path)
        for path in paths
        if path != Path(__file__).resolve() and _USE.search(path.read_text("utf-8"))
    ]


def test_no_code_uses_the_module_the_passed_over_advisory_is_in() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    paths = [ROOT / one for one in listed if (ROOT / one).is_file()]

    assert len(paths) > 100
    assert _uses(paths) == []


def test_the_scan_would_notice_a_use(tmp_path: Path) -> None:
    crossing = tmp_path / "crossing.py"
    crossing.write_text("from PIL import ImageMath\n", encoding="utf-8")

    assert _uses([crossing]) == [str(crossing)]


def test_the_security_check_passes_over_that_advisory_alone() -> None:
    workflow = (ROOT / ".github/workflows/security.yml").read_text("utf-8")

    assert re.findall(r"--ignore-vuln[ =](\S+)", workflow) == [ADVISORY]
