"""Export bench proposals pending purchase and measurement of parts (D-402).

The output directory must be new. Load every STL back before publishing it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict, fields
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import trimesh
from parts import Fit, parts
from preview import preview

_VOLUME_TOLERANCE = 0.002


def _checked_stl(body: cq.Workplane, path: Path) -> dict[str, object]:
    solid = body.val()
    if body.solids().size() != 1 or not solid.isValid():
        message = f"{path.name} must be one valid solid"
        raise ValueError(message)

    solid.exportStl(str(path), tolerance=0.03, angularTolerance=0.1, relative=False)
    mesh = trimesh.load_mesh(path)
    if not mesh.is_volume or mesh.body_count != 1:
        message = f"{path.name} must enclose one watertight volume"
        raise ValueError(message)
    if abs(mesh.volume / solid.Volume() - 1) > _VOLUME_TOLERANCE:
        message = f"{path.name} lost volume accuracy in conversion"
        raise ValueError(message)
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "size_mm": [round(float(v), 2) for v in mesh.extents],
        "volume_mm3": round(float(mesh.volume), 2),
    }


def export(fit: Fit, output: Path) -> None:
    """Write all ten verified parts with their configuration and checksums."""
    if output.exists():
        message = f"choose a new directory, {output} already exists"
        raise FileExistsError(message)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        staging = Path(scratch) / "parts"
        staging.mkdir()
        records = {}
        bodies = parts(fit)
        preview(bodies, fit, staging / "preview.svg")
        for name, body in bodies.items():
            filename = f"proposal-{name}.stl"
            records[filename] = _checked_stl(body, staging / filename)
        manifest = {
            "status": "bench proposal pending measured parts",
            "units": "mm",
            "fit_mm": asdict(fit),
            "cadquery": cq.__version__,
            "trimesh": trimesh.__version__,
            "files": records,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        staging.rename(output)


def main() -> None:
    """Export a trial fit in millimetres."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for checked STLs")
    for field in fields(Fit):
        option = "--" + field.name.replace("_", "-")
        parser.add_argument(option, type=float, default=field.default, metavar="MM")
    args = parser.parse_args()
    try:
        fit = Fit(**{f.name: getattr(args, f.name) for f in fields(Fit)})
        export(fit, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    sys.stdout.write(f"Checked bench proposals in {args.output}\n")


if __name__ == "__main__":
    main()
