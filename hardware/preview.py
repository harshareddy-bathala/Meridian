"""Assemble a reference sheet for the bench proposals pending real parts."""

from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

import cadquery as cq
from parts import HUB_HEIGHT, Fit

_SVG = "http://www.w3.org/2000/svg"


def _projection(shapes: list[cq.Workplane], width: int, height: int) -> str:
    compound = cq.Compound.makeCompound([body.val() for body in shapes])
    view = cq.exporters.getSVG(
        compound,
        {
            "width": width,
            "height": height,
            "marginLeft": 6,
            "marginTop": 6,
            "showHidden": False,
            "showAxes": False,
            "strokeColor": (24, 65, 74),
            "projectionDir": (0.55, -0.8, 0.75),
        },
    )
    svg = ElementTree.fromstring(view)
    # CadQuery emits line segments with a top-left transform. Fit their
    # visible extents to the panel after turning the lid upwards.
    points = [
        tuple(map(float, pair[1:].split(",")))
        for path in svg.iter(f"{{{_SVG}}}path")
        for pair in path.attrib["d"].split()
    ]
    ys, xs = zip(*points, strict=True)
    dx, dy = max(xs) - min(xs), max(ys) - min(ys)
    margin = max(dx, dy) * 0.04
    w, h = dx + 2 * margin, dy + 2 * margin
    svg.set("viewBox", f"{min(xs) - margin} {min(ys) - margin} {w} {h}")
    svg[0].set("transform", "rotate(90) scale(1,-1)")
    svg[0].set("stroke-width", str(max(w / width, h / height)))
    ElementTree.register_namespace("", _SVG)
    return ElementTree.tostring(svg, encoding="unicode")


def _spacer(bodies: dict[str, cq.Workplane]) -> list[cq.Workplane]:
    result = [bodies["spacer-hub"]]
    for angle, size in ((0, "long"), (90, "short"), (180, "long"), (270, "short")):
        arm = bodies[f"spacer-{size}"].translate((0, 0, HUB_HEIGHT))
        result.append(arm.rotate((0, 0, 0), (0, 0, 1), angle))
    return result


def _case(bodies: dict[str, cq.Workplane], name: str) -> list[cq.Workplane]:
    base = bodies[f"{name}-tray"]
    lift = base.val().BoundingBox().zmax + 24
    return [base, bodies[f"{name}-lid"].translate((0, 0, lift))]


def preview(bodies: dict[str, cq.Workplane], fit: Fit, output: Path) -> None:
    """Draw the same solids as the export, with lids lifted for inspection."""
    half = bodies["collar-half"]
    halves = [
        half.translate((0, 5, 0)),
        half.rotate((0, 0, 0), (0, 0, 1), 180).translate((0, -5, 0)),
    ]
    panels = [
        (
            "01",
            "QFH spacer",
            f"Guide radii {fit.short_radius:g} / {fit.long_radius:g} mm",
            40,
            122,
            720,
            _spacer(bodies),
        ),
        (
            "02",
            "Split collar",
            f"Two halves for a {fit.mast:g} mm mast",
            776,
            122,
            464,
            halves,
        ),
        (
            "03",
            "Amplifier and filter",
            "85 × 54 × 30 mm inside",
            40,
            530,
            388,
            _case(bodies, "amplifier"),
        ),
        (
            "04",
            "Receiver",
            "115 × 50 × 32 mm inside",
            446,
            530,
            388,
            _case(bodies, "sdr"),
        ),
        (
            "05",
            "Pi 5",
            f"{fit.pi_stack:g} mm from PCB underside to lid",
            852,
            530,
            388,
            _case(bodies, "pi"),
        ),
    ]
    sheet = [
        f'<svg xmlns="{_SVG}" viewBox="0 0 1280 985" font-family="sans-serif"'
        ' width="1280" height="985" fill="#173842">',
        '<rect width="1280" height="985" fill="#f4f5f0"/>',
        '<text x="40" y="49" font-size="17" fill="#206962">'
        "MERIDIAN   /   137 MHz</text>",
        '<text x="40" y="92" font-size="34" font-weight="bold">Station parts</text>',
        '<text x="1240" y="87" text-anchor="end" font-size="19">'
        "Bench proposals pending physical fit checks</text>",
    ]
    for number, name, detail, x, y, width, shapes in panels:
        sheet.extend(
            [
                f'<g transform="translate({x} {y})">',
                f'<rect width="{width}" height="390" fill="#fff" rx="8"/>',
                f'<text x="24" y="40" fill="#206962" font-size="16">{number}</text>',
                f'<text x="63" y="40" font-size="21" font-weight="bold">{name}</text>',
                f'<text x="24" y="68" fill="#47616c" font-size="16">{detail}</text>',
                '<g transform="translate(20 86)">',
                _projection(shapes, width - 40, 292),
                "</g></g>",
            ]
        )
    sheet.append(
        '<text x="40" y="960" font-size="16" fill="#47616c">'
        "Different scales across views. Lids and collar halves are separated "
        "to show their interfaces.</text></svg>"
    )
    output.write_text("\n".join(sheet), encoding="utf-8")
