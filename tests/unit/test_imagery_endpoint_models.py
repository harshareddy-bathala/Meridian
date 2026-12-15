"""The API reads exactly what the publisher writes (D-138, D-376).

The platform does not install ``meridian-ingest``, so ``/api/v1/imagery``
checks the published index and manifests with strict models of its own. This
holds the two equal: a manifest and an index the publisher's records write are
read by the API's models unchanged, and the rules that name a file or a scene
are the same text on both sides. A received scene's manifest, with its
reception and its own schema, is held the same way (D-406).

Marked as a unit test by living in ``tests/unit``: imports both, runs nothing.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime

import pytest

from meridian.api.public.models import imagery as api
from meridian.api.public.models import imagery_reception as reception_api
from meridian_ingest.imagery import model_checks, model_reception
from meridian_ingest.imagery.model import (
    MANIFEST_SCHEMA,
    RECEIVED_MANIFEST_SCHEMA,
    Annotation,
    Bounds,
    Citation,
    ImageryIndex,
    ImageryManifest,
    IndexEntry,
    Input,
    MalformedImageryError,
    Placement,
    Point,
    PublishedFile,
    Reception,
    ReceptionVerdict,
)
from meridian_ingest.raw_manifest import canonical_bytes

BOX = Bounds(77.58, 12.96, 77.60, 12.98)
ACQUIRED = datetime(2026, 11, 16, 5, 21, tzinfo=UTC)
DIGEST = "ab" * 32


def a_manifest() -> ImageryManifest:
    cite = Citation("nasa_firms", "0123456789ab row 1", "https://x.example/", "open")
    return ImageryManifest(
        area_id=3,
        area_label="Bengaluru urban",
        source_id="sentinel2_l2a",
        source_class="high_resolution",
        platform="Sentinel-2B",
        instrument="MSI",
        acquired_at=ACQUIRED,
        bounds=BOX,
        pixel_size_deg=(0.0001, 0.0001),
        resolution_m=10.0,
        cloud_fraction=None,
        cloud_method="not counted",
        rendering="as published",
        zoom_min=9,
        zoom_max=12,
        credit="Contains modified Copernicus Sentinel data 2026",
        licence="Copernicus free, full and open",
        caption="A caption.",
        caption_template="imagery-caption-1",
        annotations=(
            Annotation("area", BOX, "Bengaluru urban", "the box", (cite,)),
            Annotation("fire", Point(12.97, 77.59), "Fire", "a fire", (cite,)),
        ),
        inputs=tuple(
            Input(kind, f"ref/{kind}", DIGEST) for kind in model_checks.INPUT_KINDS
        ),
        files=tuple(
            PublishedFile(path, DIGEST, 10)
            for path in (*model_checks.REQUIRED_FILES, "tiles/12/2918/1898.webp")
        ),
    )


def test_a_manifest_the_publisher_writes_is_read_by_the_api_unchanged() -> None:
    written = a_manifest().to_json()

    read = api.SceneManifest.model_validate_json(canonical_bytes(written))

    # An archive manifest has no reception field, and the API adds none.
    assert "reception" not in written
    assert read.model_dump(mode="json", by_alias=True) == written | {
        "acquired_at": "2026-11-16T05:21:00Z"
    }


def test_an_index_the_publisher_writes_is_read_by_the_api_unchanged() -> None:
    entry = IndexEntry(
        "0123456789ab", 3, "older_record", "landsat_c2_l2", ACQUIRED, ACQUIRED, 99
    )
    written = ImageryIndex(scenes=(entry,)).to_json()

    read = api.ImageryIndexFile.model_validate_json(canonical_bytes(written))

    assert read.model_dump(mode="json", by_alias=True) == written


def test_both_sides_name_files_classes_and_inputs_by_the_same_rules() -> None:
    assert model_checks.FILE.pattern == api.FILE_PATH
    assert model_checks.HASH12.pattern == api.HASH12
    assert api.REQUIRED_FILES == model_checks.REQUIRED_FILES
    assert api.MANIFEST_SCHEMA == model_checks.MANIFEST_SCHEMA
    assert set(api.SourceClass.__args__) == set(model_checks.SOURCE_CLASSES)
    kinds = api.SceneInput.model_fields["kind"].annotation
    assert set(kinds.__args__) == set(model_checks.INPUT_KINDS)


EPOCH = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
RECEIVED_TEMPLATE = "imagery-caption-received-1"
RECEIVED_TEMPLATES = model_checks.RECEIVED_TEMPLATES


def a_placement(**changes: object) -> Placement:
    fields: dict[str, object] = {
        "verdict": "consistent",
        "reason": "95% of coast offsets within 1.4 km of the map",
        "matched": 64,
        "unmatched": 9,
        "median_km": 0.6,
        "p95_km": 1.4,
        "strips_covered": 5,
        "decoder_p95_km": None,
        "line_times": "decoder",
        "element_set_epoch": EPOCH,
    }
    return Placement(**(fields | changes))  # type: ignore[arg-type]


def a_reception(**changes: object) -> Reception:
    fields: dict[str, object] = {
        "station_id": "station-001",
        "assignment_id": "as_5f0e2c9a1b7d",
        "observation_id": "ob_ab1cd7f8c910",
        "revision": 1,
        "verdict": ReceptionVerdict(0.91, "full", "verdict-1"),
        "placement": a_placement(),
    }
    return Reception(**(fields | changes))  # type: ignore[arg-type]


def a_received_manifest(**changes: object) -> ImageryManifest:
    fields: dict[str, object] = {
        "source_id": "meridian_received",
        "source_class": "received",
        "reception": a_reception(),
        "schema": RECEIVED_MANIFEST_SCHEMA,
        "caption_template": RECEIVED_TEMPLATE,
        "inputs": (
            *(one for one in a_manifest().inputs if one.kind != "template"),
            Input("template", RECEIVED_TEMPLATE, RECEIVED_TEMPLATES[RECEIVED_TEMPLATE]),
        ),
    }
    return dataclasses.replace(a_manifest(), **(fields | changes))


def test_a_received_manifest_round_trips_with_its_reception() -> None:
    manifest = a_received_manifest()
    written = manifest.to_json()

    assert written["schema"] == "imagery-manifest-2"
    assert written["reception"] == a_reception().to_json()
    assert ImageryManifest.from_json(written) == manifest


def test_an_archive_manifest_is_unchanged_by_the_received_class() -> None:
    """No field, no schema change: every published archive scene still verifies."""
    written = a_manifest().to_json()

    assert written["schema"] == MANIFEST_SCHEMA == "imagery-manifest-1"
    assert "reception" not in written
    with pytest.raises(MalformedImageryError, match="does not know"):
        ImageryManifest.from_json(written | {"reception": None})


def test_the_schema_follows_the_class_both_ways() -> None:
    with pytest.raises(MalformedImageryError, match="imagery-manifest-2"):
        a_received_manifest(schema=MANIFEST_SCHEMA)
    with pytest.raises(MalformedImageryError, match="imagery-manifest-1"):
        dataclasses.replace(a_manifest(), schema=RECEIVED_MANIFEST_SCHEMA)
    with pytest.raises(MalformedImageryError, match="only a received scene"):
        dataclasses.replace(a_manifest(), reception=a_reception())


def test_a_reception_without_a_verdict_says_null_never_a_guess() -> None:
    manifest = a_received_manifest(reception=a_reception(verdict=None))
    written = manifest.to_json()

    assert written["reception"]["verdict"] is None  # type: ignore[index]
    assert ImageryManifest.from_json(written) == manifest


def test_missing_placement_evidence_is_null_and_never_zero() -> None:
    unverified = a_placement(
        verdict="unverified",
        reason="no coastline crossing could be matched in this image",
        matched=0,
        median_km=None,
        p95_km=None,
        strips_covered=0,
    )
    assert unverified.to_json()["p95_km"] is None
    assert unverified.to_json()["decoder_p95_km"] is None
    with pytest.raises(MalformedImageryError, match="states what it measured"):
        a_placement(median_km=None, p95_km=None)
    with pytest.raises(MalformedImageryError, match="both measured or both null"):
        a_placement(median_km=None)
    with pytest.raises(MalformedImageryError, match="line_times"):
        a_placement(line_times="pass_window")
    with pytest.raises(MalformedImageryError, match="probability_usable"):
        ReceptionVerdict(1.2, "full", "verdict-1")


def test_the_api_reads_a_received_manifest_unchanged() -> None:
    written = a_received_manifest().to_json()

    read = api.SceneManifest.model_validate_json(canonical_bytes(written))

    dumped = read.model_dump(mode="json", by_alias=True)
    assert dumped == written | {
        "acquired_at": "2026-11-16T05:21:00Z",
        "reception": written["reception"]
        | {
            "placement": written["reception"]["placement"]  # type: ignore[index]
            | {"element_set_epoch": "2026-12-14T09:00:00Z"}
        },
    }


def test_the_api_refuses_a_received_scene_in_the_archive_schema() -> None:
    written = a_received_manifest().to_json() | {"schema": MANIFEST_SCHEMA}

    with pytest.raises(ValueError, match="imagery-manifest-2"):
        api.SceneManifest.model_validate_json(canonical_bytes(written))


def test_both_sides_name_the_received_schema_alike() -> None:
    assert api.RECEIVED_MANIFEST_SCHEMA == model_checks.RECEIVED_MANIFEST_SCHEMA


def test_the_api_reads_reception_by_the_store_s_own_ids_and_refuses_numbers() -> None:
    """Observation ids are text, derived per revision; the pass is the assignment."""
    body = canonical_bytes(a_received_manifest().to_json()).decode()
    read = api.SceneManifest.model_validate_json(body)

    assert read.reception is not None
    assert read.reception.observation_id == "ob_ab1cd7f8c910"
    assert read.reception.assignment_id == "as_5f0e2c9a1b7d"
    numbered = body.replace('"ob_ab1cd7f8c910"', "812")
    with pytest.raises(ValueError, match="observation_id"):
        api.SceneManifest.model_validate_json(numbered)


def test_the_api_refuses_what_the_publisher_refuses() -> None:
    """A stated null reception on an archive scene; a consistent claim on nothing."""
    archive = a_manifest().to_json() | {"reception": None}
    with pytest.raises(ValueError, match="only a received scene's manifest"):
        api.SceneManifest.model_validate_json(canonical_bytes(archive))
    with pytest.raises(MalformedImageryError, match="states what it measured"):
        a_placement(matched=0)
    unmatched = a_received_manifest().to_json()
    placement = unmatched["reception"]["placement"]  # type: ignore[index]
    placement |= {"matched": 0, "median_km": None, "p95_km": None}
    with pytest.raises(ValueError, match="states what it measured"):
        api.SceneManifest.model_validate_json(canonical_bytes(unmatched))


@pytest.mark.parametrize(
    "weak",
    [
        {"matched": 19},
        {"strips_covered": 2},
        {"p95_km": 30.0, "median_km": 12.0},
    ],
)
def test_neither_reader_accepts_a_consistent_placement_the_check_would_not_make(
    weak: dict[str, object],
) -> None:
    """One match in one strip at 30 km is unverified by the check's own bar."""
    with pytest.raises(MalformedImageryError, match="states what it measured"):
        a_placement(**weak)
    written = a_received_manifest().to_json()
    written["reception"]["placement"] |= weak  # type: ignore[index]
    with pytest.raises(ValueError, match="states what it measured"):
        api.SceneManifest.model_validate_json(canonical_bytes(written))


def test_both_sides_hold_received_scenes_to_the_same_bar_and_templates() -> None:
    assert (
        reception_api.CONSISTENT_MIN_MATCHES,
        reception_api.CONSISTENT_MIN_STRIPS,
        reception_api.CONSISTENT_MAX_P95_KM,
    ) == (
        model_reception.CONSISTENT_MIN_MATCHES,
        model_reception.CONSISTENT_MIN_STRIPS,
        model_reception.CONSISTENT_MAX_P95_KM,
    )
    assert reception_api.RECEIVED_TEMPLATES == model_checks.RECEIVED_TEMPLATES
    assert api.RECEIVED_ONCE == model_checks.RECEIVED_ONCE
    assert api.RECEIVED_SOURCE_ID == model_checks.RECEIVED_SOURCE_ID
