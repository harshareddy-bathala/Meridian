"""Run a Meteor-M LRPT pipeline on a recording and declare its named products.

The station supervises this wrapper and SatDump in one process group (D-124).
No reader for SatDump's private file formats is assumed. Until a real recording
validates one, the report states only the decoder and the files the operator
explicitly named (D-176, D-396). A clean exit cannot establish a frame count.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from meridian_client.reception.decode_report import (
    REPORT_FORMAT,
    parse_decode_report,
    read_decode_report,
)
from meridian_client.reception.protocols import BYTES_PER_SAMPLE

_FORMATS = {"u8": "cu8", "s8": "cs8", "s16": "cs16", "cf32": "cf32"}
_PIPELINES = ("meteor_m2-x_lrpt", "meteor_m2-x_lrpt_80k")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meridian-satdump",
        description="Decode recorded Meteor-M LRPT samples with SatDump 2.",
    )
    parser.add_argument("recording", type=Path)
    parser.add_argument("report_path", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--sample-rate-hz", required=True, type=int)
    parser.add_argument("--sample-format", required=True, choices=_FORMATS)
    parser.add_argument("--pipeline", choices=_PIPELINES, default=_PIPELINES[0])
    parser.add_argument(
        "--product",
        action="append",
        nargs=2,
        metavar=("KIND", "RELATIVE_PATH"),
        help="Repeat for each expected file inside the empty output directory.",
        required=True,
    )
    return parser


def _run(args: argparse.Namespace) -> int:
    """Run in the supervised group and publish a complete report atomically."""
    recording: Path = args.recording.absolute()
    output: Path = args.output_dir.absolute()
    report: Path = args.report_path.absolute()
    if not recording.is_file() or args.sample_rate_hz <= 0:
        raise ValueError("expected a recording file and a positive sample rate")
    count, remainder = divmod(
        recording.stat().st_size, BYTES_PER_SAMPLE[args.sample_format]
    )
    if not count or remainder:
        raise ValueError("the recording must contain whole complex samples")
    duration_s = count / args.sample_rate_hz
    body = {
        "format": REPORT_FORMAT,
        "decoder": "satdump",
        "products": [{"kind": kind, "path": path} for kind, path in args.product],
    }
    parse_decode_report(body, recording_duration_s=duration_s)
    if report.exists() or report.is_symlink():
        raise ValueError("report path already exists")
    if report.resolve().is_relative_to(output.resolve()):
        raise ValueError("report path must be outside the output directory")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("SatDump needs an empty output directory")
    result = subprocess.run(
        [
            "satdump",
            "pipeline",
            args.pipeline,
            "baseband",
            str(recording),
            str(output),
            "--samplerate",
            str(args.sample_rate_hz),
            "--baseband_format",
            _FORMATS[args.sample_format],
        ],
        shell=False,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    _write_report(report, output, body, duration_s)
    return result.returncode


def _write_report(
    report: Path, output: Path, body: dict[str, object], duration_s: float
) -> None:
    """Require each declared path to exist within the output, including symlinks."""
    with tempfile.TemporaryDirectory(dir=report.parent) as temporary:
        partial = Path(temporary) / report.name
        partial.write_text(json.dumps(body), encoding="utf-8")
        checked = read_decode_report(
            partial, recording_duration_s=duration_s, output_dir=output
        )
        for one in checked.products:
            if not (output / one.path).stat().st_size:
                raise ValueError(f"empty product {one.path}")
        partial.replace(report)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the decoder, leaving diagnostics in the capture's decoder logs."""
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.stderr.write(f"meridian-satdump: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
