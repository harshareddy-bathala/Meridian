"""A received pass made into scenes: one per area it covers, each stating its reception.

The pass is the georeferencing test's fixture (``test_imagery_swath.py``): a
synthetic Meteor-like element set, a nominal scan table, and an image drawn
from the true ground under each pixel with an oblique coast. It is a test's
own picture, never published: these tests build into a temporary directory.

Reference: docs/DECISIONS.md D-394, D-406.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from meridian.api.public.models import imagery as api
from meridian.orbit.scan_geometry import scan_ground_points
from meridian.orbit.types import ElementSet
from meridian_ingest import cli_imagery_run
from meridian_ingest.imagery.areas import read_published_areas
from meridian_ingest.imagery.coastline import check_coastline
from meridian_ingest.imagery.model import (
    Bounds,
    ImageryManifest,
    Input,
    MalformedImageryError,
    Reception,
    ReceptionVerdict,
)
from meridian_ingest.imagery.publish import (
    Published,
    publish_scene,
    read_index,
    scratch_directory,
)
from meridian_ingest.imagery.received import (
    ReceivedPass,
    build_received_scene,
    placement_of,
)
from meridian_ingest.imagery.swath import ControlGrid, pixel_positions
from meridian_ingest.raw_manifest import canonical_bytes
from meridian_ingest.raw_store import RawStore

METEOR_LIKE = ElementSet(
    satellite_id="norad:57166",
    epoch=datetime(2026, 9, 21, tzinfo=UTC),
    line1="1 57166U 23091A   26264.00000000  .00000000  00000-0  00000-0 0  9990",
    line2="2 57166  98.7000 120.0000 0001000  90.0000 270.0000 14.20000000 10000",
)
START = datetime(2026, 9, 21, 0, 20, tzinfo=UTC)
LINE_S = 1.0 / 6.0
ROWS, COLS, EVERY = 481, 301, 16
ANGLES = np.linspace(-15.0, 15.0, COLS)
AREA_ID = 7
DIGEST = "cd" * 32


def _positions(late_s: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    rows = tuple(range(0, ROWS, EVERY))
    cols = tuple(range(0, COLS, 10))
    times = [START + timedelta(seconds=r * LINE_S + late_s) for r in rows]
    points = scan_ground_points(METEOR_LIKE, times, [float(ANGLES[c]) for c in cols])
    lat = np.array([[p.lat_deg if p else np.nan for p in row] for row in points])
    lon = np.array([[p.lon_deg if p else np.nan for p in row] for row in points])
    grid = ControlGrid(rows=rows, cols=cols, lat_deg=lat, lon_deg=lon)
    lat_px, lon_px, _ = pixel_positions(grid, (ROWS, COLS))
    return lat_px, lon_px


TRUE_LAT, TRUE_LON = _positions()
LAT_C = float(TRUE_LAT[ROWS // 2, COLS // 2])
LON_C = float(TRUE_LON[ROWS // 2, COLS // 2])
LAND = [
    {
        "type": "Polygon",
        "coordinates": [
            [
                [LON_C - 10.0, LAT_C - 10.0],
                [LON_C + 30.0, LAT_C - 10.0],
                [LON_C + 30.0, LAT_C + 10.0],
                [LON_C + 10.0, LAT_C + 10.0],
                [LON_C - 10.0, LAT_C - 10.0],
            ]
        ],
    }
]
SEEN = TRUE_LON > LON_C + (TRUE_LAT - LAT_C)
IMAGE = np.clip(
    np.where(SEEN, 170.0, 35.0)
    + np.random.default_rng(11).normal(0.0, 5.0, size=SEEN.shape),
    0,
    255,
).astype(np.uint8)
INSIDE = Bounds(LON_C - 0.6, LAT_C - 0.3, LON_C + 0.6, LAT_C + 0.3)


OB_1, OB_2 = "ob_ab1cd7f8c910", "ob_17e3898144b9"
"""Two revisions' public ids, as migration 0005 derives them (D-027)."""


def a_pass(late_s: float = 0.0, **changes: object) -> ReceivedPass:
    """The fixture pass, placed with line times ``late_s`` late."""
    lat, lon = _positions(late_s)
    check = check_coastline(IMAGE, lat, lon, LAND)
    reception = Reception(
        station_id="station-001",
        assignment_id="as_5f0e2c9a1b7d",
        observation_id=OB_1,
        revision=1,
        verdict=ReceptionVerdict(0.91, "full", "verdict-1"),
        placement=placement_of(check, METEOR_LIKE.epoch),
    )
    fields: dict[str, object] = {
        "channel": IMAGE,
        "lat_deg": lat,
        "lon_deg": lon,
        "acquired_at": START,
        "platform": "Meteor-M N2-4",
        "channel_name": "channel 2 (0.7–1.1 µm)",
        "reception": reception,
        "simulated": False,
        "inputs": tuple(
            Input(kind, f"ref/{kind}", DIGEST)
            for kind in ("product", "element_set", "observation", "coastline")
        ),
    }
    return ReceivedPass(**(fields | changes))  # type: ignore[arg-type]


def summary_for(tmp_path: Path, box: Bounds) -> Path:
    body = {
        "schema": "areas-summary-1",
        "report_sha256": "ab" * 32,
        "areas": [
            {
                "area_id": AREA_ID,
                "label": "Test coast",
                "area_km2": 8.0,
                "bbox": box.to_list(),
            }
        ],
        "changes": [],
    }
    path = tmp_path / "areas-summary.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def build(
    tmp_path: Path,
    passed: ReceivedPass,
    box: Bounds = INSIDE,
    directory: Path | None = None,
) -> ImageryManifest | None:
    summary = summary_for(tmp_path, box)
    published = read_published_areas(summary)
    return build_received_scene(
        RawStore(tmp_path / "raw"),
        passed,
        directory or tmp_path / "scene",
        area=published.areas[0],
        published=published,
        summary_path=summary,
    )


def test_a_pass_over_an_area_becomes_a_received_scene_stating_its_reception(
    tmp_path: Path,
) -> None:
    manifest = build(tmp_path, a_pass())

    assert manifest is not None
    assert (manifest.source_class, manifest.schema) == (
        "received",
        "imagery-manifest-2",
    )
    assert manifest.reception is not None
    assert manifest.reception.placement.verdict == "consistent"
    assert manifest.cloud_fraction is None and manifest.simulated is False
    assert {"product", "element_set", "observation", "coastline", "template"} <= {
        one.kind for one in manifest.inputs
    }
    for one in manifest.files:
        data = (tmp_path / "scene" / one.path).read_bytes()
        assert hashlib.sha256(data).hexdigest() == one.sha256
    assert ImageryManifest.from_json(manifest.to_json()) == manifest
    written = canonical_bytes(manifest.to_json())
    assert api.SceneManifest.model_validate_json(written).reception is not None


def test_the_caption_says_whose_reception_it_is_and_how_it_was_placed(
    tmp_path: Path,
) -> None:
    manifest = build(tmp_path, a_pass())

    assert manifest is not None
    text = manifest.caption
    assert text.startswith(
        "Image of Test coast received by Meridian station station-001"
    )
    assert "Meteor-M N2-4's MSU-MR, channel 2" in text
    assert "checked against a coastline map: 95% of coast offsets within" in text
    assert "chance that this pass is usable at 91%" in text
    assert "not taken from an archive" in text


def test_a_pass_placed_with_late_times_says_so_before_anything_else(
    tmp_path: Path,
) -> None:
    manifest = build(tmp_path, a_pass(late_s=2.0))

    assert manifest is not None
    assert manifest.reception is not None
    assert manifest.reception.placement.verdict == "unverified"
    second = manifest.caption.split(". ", 1)[1]
    assert second.startswith("Placement unverified: 95% of coast offsets within")


def test_an_area_the_pass_barely_covers_gets_no_scene_and_nothing_is_written(
    tmp_path: Path,
) -> None:
    far = Bounds(LON_C + 30.0, LAT_C - 0.3, LON_C + 31.0, LAT_C + 0.3)

    assert build(tmp_path, a_pass(), far) is None
    assert not (tmp_path / "scene").exists()


def test_a_pass_that_is_simulated_or_unpinned_is_refused() -> None:
    for flag in (True, None, 0):
        with pytest.raises(ValueError, match="only a measured reception"):
            a_pass(simulated=flag)
    with pytest.raises(ValueError, match="'coastline'"):
        a_pass(inputs=(Input("product", "ref/product", DIGEST),) * 1)


NOW = datetime(2026, 9, 21, 6, 0, tzinfo=UTC)
PASS = a_pass()


def publish(tmp_path: Path, passed: ReceivedPass) -> Published:
    root = tmp_path / "imagery"
    root.mkdir(exist_ok=True)
    scratch = scratch_directory(root)
    manifest = build(tmp_path, passed, directory=scratch)
    assert manifest is not None
    return publish_scene(root, scratch, manifest, now=NOW, max_bytes=10**9)


def with_reception(passed: ReceivedPass, **changes: object) -> ReceivedPass:
    reception = dataclasses.replace(passed.reception, **changes)  # type: ignore[arg-type]
    return dataclasses.replace(passed, reception=reception)


def test_the_same_reception_published_twice_is_held_once(tmp_path: Path) -> None:
    first = publish(tmp_path, PASS)
    again = publish(tmp_path, PASS)

    assert first.written and not again.written
    assert again.hash == first.hash
    assert len(read_index(tmp_path / "imagery").scenes) == 1


def test_a_revised_verdict_replaces_the_picture_even_when_the_caption_is_the_same(
    tmp_path: Path,
) -> None:
    """The method is not in the caption; the reception still differs (Codex, S-7)."""
    first = publish(tmp_path, PASS)
    revised = with_reception(
        PASS,
        revision=2,
        observation_id=OB_2,
        verdict=ReceptionVerdict(0.91, "full", "verdict-2"),
    )
    second = publish(tmp_path, revised)

    listed = read_index(tmp_path / "imagery").scenes
    assert second.written and second.hash != first.hash
    assert [one.hash for one in listed] == [second.hash]


def test_two_stations_passes_in_the_same_second_stay_two_pictures(
    tmp_path: Path,
) -> None:
    first = publish(tmp_path, PASS)
    other = publish(
        tmp_path,
        with_reception(
            PASS,
            station_id="station-002",
            assignment_id="as_93c4d1e0a2f6",
            observation_id="ob_c9af5b1250c9",
        ),
    )

    listed = {one.hash for one in read_index(tmp_path / "imagery").scenes}
    assert listed == {first.hash, other.hash}


def test_an_older_revision_never_replaces_a_later_one(tmp_path: Path) -> None:
    """Revisions published out of order leave the later one shown (Codex, S-7)."""
    later = publish(tmp_path, with_reception(PASS, revision=2, observation_id=OB_2))
    older = publish(tmp_path, PASS)

    listed = read_index(tmp_path / "imagery").scenes
    assert not older.written and older.hash == later.hash
    assert "later revision" in older.said
    assert [one.hash for one in listed] == [later.hash]


def test_a_corrected_verdict_at_the_same_revision_replaces_the_picture(
    tmp_path: Path,
) -> None:
    first = publish(tmp_path, PASS)
    corrected = publish(
        tmp_path, with_reception(PASS, verdict=ReceptionVerdict(0.4, "snr", "v-2"))
    )

    listed = read_index(tmp_path / "imagery").scenes
    assert corrected.written and [one.hash for one in listed] == [corrected.hash]
    assert corrected.hash != first.hash


def test_a_new_coastline_map_behind_the_same_picture_is_a_new_scene(
    tmp_path: Path,
) -> None:
    """Placement measured against another map is other evidence (rule 8)."""
    first = publish(tmp_path, PASS)
    remapped = tuple(
        Input(one.kind, one.ref, "ef" * 32) if one.kind == "coastline" else one
        for one in PASS.inputs
    )
    second = publish(tmp_path, dataclasses.replace(PASS, inputs=remapped))

    listed = read_index(tmp_path / "imagery").scenes
    assert second.written and [one.hash for one in listed] == [second.hash]
    assert second.hash != first.hash


def _edited(inputs: tuple[Input, ...], how: str) -> tuple[Input, ...]:
    """The inputs with one dropped, doubled, or a template's digest changed."""
    verb, _, kind = how.partition(":")
    if verb == "drop":
        return tuple(one for one in inputs if one.kind != kind)
    if verb == "twice":
        return (*inputs, *(one for one in inputs if one.kind == kind))
    return tuple(
        Input(one.kind, one.ref, kind) if one.kind == "template" else one
        for one in inputs
    )


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"simulated": True}, "measured reception"),
        ({"source_id": "sentinel2_l2a_earth_search"}, "source is meridian_received"),
        ({"cloud_fraction": 0.1}, "no cloud fraction"),
        ({"inputs": (Input("template", "t", "ab" * 32),)}, "pinned to"),
        ("drop:template", "exactly once"),
        ("drop:areas_summary", "exactly once"),
        ("twice:product", "exactly once"),
        ("template:" + "ab" * 32, "its own caption template"),
    ],
)
def test_a_received_manifest_is_measured_ours_and_pinned_on_both_sides(
    tmp_path: Path, change: dict[str, object] | str, said: str
) -> None:
    manifest = build(tmp_path, PASS)
    assert manifest is not None
    if isinstance(change, str):
        change = {"inputs": _edited(manifest.inputs, change)}
    with pytest.raises(MalformedImageryError, match=said):
        dataclasses.replace(manifest, **change)  # type: ignore[arg-type]
    body = json.loads(canonical_bytes(manifest.to_json())) | {
        key: [one.to_json() for one in value] if key == "inputs" else value
        for key, value in change.items()
    }
    with pytest.raises(ValueError, match=said):
        api.SceneManifest.model_validate_json(json.dumps(body))


def test_the_area_and_summary_are_the_ones_the_scene_cites(tmp_path: Path) -> None:
    """A wider box under the same id, or a summary swapped after it was read,
    would put markers from one file under another's digest (Codex, S-7)."""
    summary = summary_for(tmp_path, INSIDE)
    published = read_published_areas(summary)
    (area,) = published.areas
    wider = dataclasses.replace(area, bounds=Bounds(-180.0, -80.0, 180.0, 80.0))
    with pytest.raises(MalformedImageryError, match="not an area the summary"):
        build_received_scene(
            RawStore(tmp_path / "raw"),
            PASS,
            tmp_path / "a",
            area=wider,
            published=published,
            summary_path=summary,
        )
    summary.write_text(summary.read_text() + " ", encoding="utf-8")
    with pytest.raises(MalformedImageryError, match="changed after its areas"):
        build_received_scene(
            RawStore(tmp_path / "raw"),
            PASS,
            tmp_path / "b",
            area=area,
            published=published,
            summary_path=summary,
        )
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()


def test_an_observation_id_must_be_its_assignment_s_revision() -> None:
    """Migration 0005 derives the id; a pair that does not agree is refused."""
    with pytest.raises(MalformedImageryError, match="assignment's revision"):
        dataclasses.replace(PASS.reception, revision=2)
    body = PASS.reception.to_json() | {"revision": 2}
    with pytest.raises(ValueError, match="assignment's revision"):
        api.SceneReception.model_validate_json(json.dumps(body))


def test_verify_says_it_has_not_rebuilt_a_received_scene(tmp_path: Path) -> None:
    """Never a rebuild claimed that was not made: the reader is still owed."""
    manifest = build(tmp_path, PASS)
    assert manifest is not None
    with pytest.raises(LookupError, match="does not claim to have rebuilt"):
        cli_imagery_run._rebuilt(manifest, None, tmp_path / "s.json")  # type: ignore[arg-type]
