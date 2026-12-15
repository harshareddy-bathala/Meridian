"""Check the bench proposals pending real hardware (D-402).

Run from this directory with the CAD environment. Coordinates below are
independent checks of dimensions a physical test fit will have to confirm.
"""

from __future__ import annotations

import hashlib
import json
import unittest
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
from export import export
from parts import Fit, parts


def _contains(body: cq.Workplane, xyz: tuple[float, float, float]) -> bool:
    return bool(body.solids().val().isInside(xyz))


class CheckFit(unittest.TestCase):
    """Verify modelled fit, distinct from measured fit on printed parts."""

    @classmethod
    def setUpClass(cls) -> None:
        """Build the solids once for the shared dimensional checks."""
        cls.bodies = parts(Fit())

    def test_pi_mounting_pattern(self) -> None:
        """Check all four through holes and their supporting posts."""
        tray = self.bodies["pi-tray"]
        for x, y in product((-39, 19), (-24.5, 24.5)):
            for z in (1, 8):
                self.assertFalse(_contains(tray, (x, y, z)))
                self.assertTrue(_contains(tray, (x + 2, y, z)))
            self.assertFalse(_contains(tray, (x + 2, y, 9)))
        # Board and access for the two ends and the USB-C edge.
        board = cq.Workplane("XY").box(85, 56, 1.6).translate((0, 0, 9.3))
        self.assertEqual(tray.intersect(board).solids().size(), 0)
        for point in ((48, 0, 12), (-48, 0, 12), (-31, -33, 12)):
            self.assertFalse(_contains(tray, point))

    def test_cases(self) -> None:
        """Check corresponding fasteners, vents, clear volumes and entries."""
        for name, x, y, height in (
            ("pi", 93, 64, 46),
            ("sdr", 115, 50, 32),
            ("amplifier", 85, 54, 30),
        ):
            tray, lid = self.bodies[f"{name}-tray"], self.bodies[f"{name}-lid"]
            for body in (tray, lid):
                for a, b in product((-1, 1), repeat=2):
                    centre = (a * x / 2, b * (y / 2 + 4))
                    self.assertFalse(_contains(body, (*centre, 1)))
                    self.assertTrue(_contains(body, (centre[0] + 3, centre[1], 1)))
            self.assertAlmostEqual(tray.val().BoundingBox().zlen, height + 2.5)
            self.assertFalse(_contains(lid, (0, 0, 1)))
            self.assertTrue(_contains(lid, (3.5, 0, 1)))
            self.assertTrue(_contains(tray, (0, 0, 1)))
            self.assertFalse(_contains(tray, (0, 0, 3)))
            if name != "pi":
                for sign in (-1, 1):
                    self.assertFalse(_contains(tray, (sign * (x / 2 + 1), 0, 12)))
                    self.assertFalse(_contains(tray, (x / 4, sign * (y - 9) / 2, 1)))

    def test_spacer(self) -> None:
        """Check eight shared bolt bores and both trial radii."""
        hub = self.bodies["spacer-hub"]
        self.assertFalse(_contains(hub, (12.8, 0, 2)))
        self.assertTrue(_contains(hub, (13.1, 0, 2)))
        for name, radius in (("short", 125), ("long", 135)):
            arm = self.bodies[f"spacer-{name}"]
            self.assertFalse(_contains(arm, (radius, 0, 2)))
            self.assertTrue(_contains(arm, (radius, 3, 2)))
            for r in (26, 39):
                self.assertFalse(_contains(arm, (r, 0, 2)))
                self.assertTrue(_contains(arm, (r, 3, 2)))
                for x, y in ((r, 0), (0, r), (-r, 0), (0, -r)):
                    self.assertFalse(_contains(hub, (x, y, 2)))
                    self.assertTrue(_contains(hub, (x + 3, y, 2)))

    def test_collar(self) -> None:
        """The bore clears the trial mast and the bolts pass across the split."""
        half = self.bodies["collar-half"]
        other = half.rotate((0, 0, 0), (0, 0, 1), 180)
        mast = cq.Workplane("XY").circle(12.5).extrude(16)
        self.assertEqual(half.intersect(mast).solids().size(), 0)
        self.assertEqual(half.intersect(other).solids().size(), 0)
        for x in (-19.5, 19.5):
            for body, sign in [(half, 1), (other, -1)]:
                self.assertFalse(_contains(body, (x, sign * 10, 8)))
                self.assertTrue(_contains(body, (x, sign * 10, 12)))

    def test_dimensions(self) -> None:
        """Reject out-of-range or non-finite dimensions before meshing."""
        for bad in ({"mast": 35}, {"wire": float("nan")}, {"long_radius": 100}):
            with self.assertRaises(ValueError):
                Fit(**bad)

    def test_adjusted_export(self) -> None:
        """Read back an alternate fit and keep the first output intact."""
        with TemporaryDirectory() as folder:
            output = Path(folder) / "fit"
            export(Fit(mast=30, wire=6, short_radius=55, long_radius=180), output)
            record = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            sheet = (output / "preview.svg").read_text(encoding="utf-8")
            self.assertIn("30 mm mast", sheet)
            self.assertIn("55 / 180 mm", sheet)
            self.assertEqual(len(record["files"]), 10)
            self.assertEqual(record["fit_mm"]["mast"], 30)
            for name, attrs in record["files"].items():
                digest = hashlib.sha256((output / name).read_bytes()).hexdigest()
                self.assertEqual(attrs["sha256"], digest)
            with self.assertRaises(FileExistsError):
                export(Fit(), output)


if __name__ == "__main__":
    unittest.main()
