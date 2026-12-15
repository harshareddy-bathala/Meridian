# Station parts for a 137 MHz bench

**Proposals pending purchase and measurement of the parts.** The fixed QFH,
two radio trays and vented Pi 5 case follow [the station design](../docs/PROJECT.md#15-station-overview)
and [D-402](../docs/DECISIONS.md#d-402--check-the-fit-of-the-fixed-station-on-a-bench).
These are indoor fit checks. The collar has no load rating. The trays are open
to air and water. Keep them off a roof.

## Generate the parts

Use a separate environment on the design machine. The station client and
platform need none of these packages. From the repository root run

```sh
uv venv --python 3.11 data/cad-venv
uv pip install --python data/cad-venv/bin/python -r hardware/requirements.txt
data/cad-venv/bin/python hardware/check_fit.py -v
data/cad-venv/bin/python hardware/export.py data/station-parts
```

Open `data/station-parts/preview.svg` to see the five assemblies. The ten
`proposal-*.stl` files use millimetres. Import at 1:1. Each distinct part is
exported once. The exporter checks for one valid solid, reloads each mesh and
requires one connected, watertight volume with consistent winding and less
than 0.2% volume difference from the solid. This tolerance checks conversion
only. The manifest records the inputs, tool versions, sizes, volumes and file
hashes. A new output directory keeps each trial separate.

Adjust the trial dimensions after measuring the parts. For example, to check
a 28 mm mast with a taller Pi stack, run

```sh
data/cad-venv/bin/python hardware/export.py data/fit-28 \
    --mast 28 --wire 3 --short-radius 125 --long-radius 135 --pi-stack 46
```

## Print quantities and fit checks

| Assembly | Files after the `proposal-` prefix | Copies for one assembly | Proposed fit |
|---|---|---|---|
| QFH spacer | `spacer-hub`, `spacer-short`, `spacer-long` | 1, 2, 2 | Two matching arms opposite one another, eight M3 through bolts |
| Mast collar | `collar-half` | 2 | Turn one half 180° around Z, two M4 through bolts |
| Amplifier and filter | `amplifier-tray`, `amplifier-lid` | 1 each | 85 × 54 × 30 mm inside |
| Receiver | `sdr-tray`, `sdr-lid` | 1 each | 115 × 50 × 32 mm inside |
| Pi 5 | `pi-tray`, `pi-lid` | 1 each | 93 × 64 mm inside, 6 mm posts and 40 mm above the support plane |

- Print flat with Z up. The split spacer keeps each default part within
  125 × 100 mm. Its central bore has 0.8 mm diametral clearance over the mast.
  Fit the collar beneath the hub. Its two faces leave 1.2 mm total tightening
  gap at nominal diameter. Check clamping on a short offcut first.
- The two radii locate wire guides on a single level. Each guide has 1 mm
  diametral clearance. Test the wire angle, bend and insulation on an arm
  before printing more levels. The radii are trial dimensions. Element
  lengths, pitch, feed, phasing and tuning still require an antenna design and
  measurement. No resonance or reception result is implied.
- The three lids take four M3 through bolts each. Size bolts and nuts against
  the printed stack. The two radio trays have opposing 24 mm cable openings
  and paired slots for retaining straps. Allow room for insulation, cable
  strain relief and the mated connectors in the [receive circuit](circuit.md).
- The [Pi 5 mechanical drawing](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf)
  gives an 85 × 56 mm board, a 58 × 49 mm hole pattern and a 3.5 mm datum.
  USB and Ethernet face +X, power and HDMI face −Y. Use the four M2.5
  through holes. Measure from the board underside to the tallest part of the
  actual cooler and NVMe assembly. Select `--pi-stack` with extra room for
  airflow. Check underside clearance, connector access and cable bends before
  power, then verify temperatures under a sustained decode with the lid on.
