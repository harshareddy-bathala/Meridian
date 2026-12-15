"""Bench proposals pending purchase and measurement of parts (D-402).

XY is the print bed, Z is up. All dimensions are millimetres. Each workplane
holds one solid. Mating parts share coordinates to allow interference checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from math import isfinite

import cadquery as cq

WALL = 2.5
M3_CLEAR = 3.5
PI_FEET = tuple(product((-39.0, 19.0), (-24.5, 24.5)))
"""Pi 5 mounting centres relative to its 85 × 56 board centre, USB at +X."""

ARM_BOLTS = (26.0, 39.0)
ARM_BASE = 19.0
HUB_HEIGHT = 5.0
STANDOFF = 6.0


@dataclass(frozen=True)
class Fit:
    """Trial dimensions in mm. Replace them with bench measurements."""

    mast: float = 25.0
    wire: float = 3.0
    short_radius: float = 125.0
    long_radius: float = 135.0
    pi_stack: float = 40.0

    def __post_init__(self) -> None:
        """Keep bores and fasteners inside the available material."""
        limits = (
            ("mast", self.mast, 20, 30),
            ("wire", self.wire, 1, 6),
            ("short_radius", self.short_radius, 55, 180),
            ("long_radius", self.long_radius, self.short_radius, 180),
            ("pi_stack", self.pi_stack, 25, 65),
        )
        for name, value, low, high in limits:
            if not isfinite(value) or not low <= value <= high:
                message = f"{name} must be within {low} to {high} mm"
                raise ValueError(message)


def _slab(x: float, y: float, z: float, radius: float = 0) -> cq.Workplane:
    shape = cq.Workplane("XY").box(x, y, z, centered=(True, True, False))
    return shape.edges("|Z").fillet(radius) if radius else shape


def _hub(fit: Fit) -> cq.Workplane:
    """One centre shared by two opposing pairs of removable spacer arms."""
    body = _slab(92, 44, HUB_HEIGHT, 5).union(_slab(44, 92, HUB_HEIGHT, 5))
    holes = [(sign * r, 0) for sign in (-1, 1) for r in ARM_BOLTS]
    holes += [(y, x) for x, y in holes]
    body = body.faces(">Z").workplane().pushPoints(holes).hole(M3_CLEAR)
    return body.faces(">Z").workplane().hole(fit.mast + 0.8)


def _arm(radius: float, fit: Fit) -> cq.Workplane:
    """An arm along +X, with its wire guide at the specified mast radius."""
    length = radius + 8 - ARM_BASE
    plate = _slab(length, 16, 4, 5).translate((ARM_BASE + length / 2, 0, 0))
    holes = [(r, 0) for r in ARM_BOLTS]
    plate = plate.faces(">Z").workplane().pushPoints(holes).hole(M3_CLEAR)
    return plate.faces(">Z").workplane().center(radius, 0).hole(fit.wire + 1)


def _collar(fit: Fit) -> cq.Workplane:
    """Half a collar. Turn the second copy 180° about Z for a 1.2 mm gap."""
    depth = fit.mast / 2 + 6
    offset = depth / 2 + 0.6
    half = _slab(fit.mast + 30, depth, 16, 3).translate((0, offset, 0))
    half = half.cut(cq.Workplane("XY").circle(fit.mast / 2).extrude(16))
    bolts = [(sign * (fit.mast / 2 + 7), 8) for sign in (-1, 1)]
    tool = cq.Workplane("XZ").pushPoints(bolts).circle(2.25).extrude(-depth - 2)
    return half.cut(tool)


@dataclass(frozen=True)
class Case:
    """Clear internal length, width and height, plus four external bolt ears."""

    length: float
    width: float
    height: float

    @property
    def bolts(self) -> list[tuple[float, float]]:
        """M3 hole centres outside the payload envelope."""
        return list(
            product(
                (-self.length / 2, self.length / 2),
                (-self.width / 2 - 4, self.width / 2 + 4),
            )
        )

    def _blank(self, height: float) -> cq.Workplane:
        shell = _slab(self.length + 2 * WALL, self.width + 2 * WALL, height, 4)
        ears = cq.Workplane("XY").pushPoints(self.bolts).circle(5).extrude(height)
        holes = cq.Workplane("XY").pushPoints(self.bolts).circle(M3_CLEAR / 2)
        return shell.union(ears).cut(holes.extrude(height))

    def lid(self) -> cq.Workplane:
        """A flat, removable lid with rounded through vents."""
        vents = cq.Workplane("XY").rarray(7, 1, 9, 1)
        slots = vents.slot2D(self.width - 14, 3.5, angle=90).extrude(WALL)
        return self._blank(WALL).cut(slots)

    def tray(self) -> cq.Workplane:
        """Hollow the tray, keeping a solid floor and bolt ears."""
        cavity = _slab(self.length, self.width, self.height + 1, 1)
        return self._blank(self.height + WALL).cut(cavity.translate((0, 0, WALL)))

    def radio_tray(self) -> cq.Workplane:
        """Opposing cable entries and two pairs of reusable tie slots."""
        opening = _slab(self.length + 12, 24, self.height).translate((0, 0, WALL + 3))
        straps = cq.Workplane("XY").rarray(self.length / 2, self.width - 9, 2, 2)
        return self.tray().cut(opening).cut(straps.rect(6, 2.5).extrude(WALL))

    def pi_tray(self) -> cq.Workplane:
        """Clear both ends and the power/HDMI edge. Keep the fourth wall."""
        ends = _slab(self.length + 12, 56, self.height)
        power = _slab(78, 12, self.height).translate((0, -self.width / 2, 0))
        tray = self.tray().cut(ends.union(power).translate((0, 0, WALL + STANDOFF - 2)))
        posts = cq.Workplane("XY").pushPoints(PI_FEET).circle(3)
        holes = cq.Workplane("XY").pushPoints(PI_FEET).circle(1.4)
        return tray.union(posts.extrude(WALL + STANDOFF)).cut(
            holes.extrude(WALL + STANDOFF)
        )


def parts(fit: Fit) -> dict[str, cq.Workplane]:
    """Return a set of proposed solids, one per distinct print."""
    pi = Case(93, 64, fit.pi_stack + STANDOFF)
    sdr = Case(115, 50, 32)
    amplifier = Case(85, 54, 30)
    return {
        "spacer-hub": _hub(fit),
        "spacer-short": _arm(fit.short_radius, fit),
        "spacer-long": _arm(fit.long_radius, fit),
        "collar-half": _collar(fit),
        "pi-tray": pi.pi_tray(),
        "pi-lid": pi.lid(),
        "sdr-tray": sdr.radio_tray(),
        "sdr-lid": sdr.lid(),
        "amplifier-tray": amplifier.radio_tray(),
        "amplifier-lid": amplifier.lid(),
    }
