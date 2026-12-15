"""Exercise the wrapper with simulated samples and a stand-in SatDump."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from meridian_client import satdump

PROGRAM = """
from pathlib import Path
import sys
assert sys.argv[1:4] == ['pipeline', 'meteor_m2-x_lrpt', 'baseband']
assert Path(sys.argv[4]).read_bytes() == b'\\x80\\x7f' * 1024
assert sys.argv[6:] == ['--samplerate', '1024000', '--baseband_format', 'cu8']
target = Path(sys.argv[5]) / 'product.dat'
"""


def setup(tmp_path, monkeypatch, body):
    executable = tmp_path / "satdump"
    executable.write_text(f"#!{sys.executable}\n{PROGRAM}{body}\n")
    executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    recording = tmp_path / "simulated pass; capture.u8"
    recording.write_bytes(b"\x80\x7f" * 1024)
    return [
        str(recording),
        str(tmp_path / "report.json"),
        "--output-dir",
        str(tmp_path / "output"),
        "--sample-rate-hz",
        "1024000",
        "--sample-format",
        "u8",
        "--product",
        "lrpt",
        "product.dat",
    ]


def test_only_declared_products_are_reported(tmp_path, monkeypatch):
    argv = setup(
        tmp_path,
        monkeypatch,
        """
target.write_bytes(b'simulated')
target.with_name("ignored.png").write_bytes(b'ignored')
""",
    )
    assert satdump.main(argv) == 0
    assert json.loads(Path(argv[1]).read_text()) == {
        "format": 1,
        "decoder": "satdump",
        "products": [{"kind": "lrpt", "path": "product.dat"}],
    }


@pytest.mark.parametrize(
    "body",
    [
        "raise SystemExit(2)",
        "pass",
        "target.touch()",
        "target.symlink_to(sys.argv[4])",
        "target.symlink_to(target.name)",
    ],
)
def test_failures_never_publish_a_report(tmp_path, monkeypatch, body):
    argv = setup(tmp_path, monkeypatch, body)
    assert satdump.main(argv) == 1
    assert not Path(argv[1]).exists()


@pytest.mark.parametrize("bad", ["../pass.u8", "/etc/passwd", "a/../output"])
def test_unsafe_declaration_refused_before_launch(tmp_path, monkeypatch, bad):
    argv = setup(tmp_path, monkeypatch, "target.touch()")
    argv[-1] = bad
    assert satdump.main(argv) == 1
    assert not Path(argv[3]).exists()


def test_stale_output_is_refused(tmp_path, monkeypatch):
    argv = setup(tmp_path, monkeypatch, "pass")
    output = Path(argv[3])
    output.mkdir()
    (output / "product.dat").write_bytes(b"earlier pass")
    assert satdump.main(argv) == 1
    assert not Path(argv[1]).exists()


def test_truncated_input_is_refused(tmp_path, monkeypatch):
    argv = setup(tmp_path, monkeypatch, "pass")
    Path(argv[0]).write_bytes(b"odd")
    assert satdump.main(argv) == 1
    assert not Path(argv[3]).exists()


def test_a_second_product_may_be_nested(tmp_path, monkeypatch):
    argv = setup(
        tmp_path,
        monkeypatch,
        """
target.write_bytes(b'simulated')
(target.parent / 'images').mkdir()
(target.parent / 'images' / 'pass.png').write_bytes(b'simulated image')
""",
    )
    argv.extend(["--product", "image", "images/pass.png"])
    assert satdump.main(argv) == 0
    assert json.loads(Path(argv[1]).read_text())["products"] == [
        {"kind": "lrpt", "path": "product.dat"},
        {"kind": "image", "path": "images/pass.png"},
    ]


def test_one_missing_product_invalidates_the_report(tmp_path, monkeypatch):
    argv = setup(tmp_path, monkeypatch, "target.write_bytes(b'simulated')")
    argv.extend(["--product", "image", "images/pass.png"])
    assert satdump.main(argv) == 1
    assert not Path(argv[1]).exists()
