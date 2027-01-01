"""What moves a live stream's marks, read from a real database.

Two things are pinned. Each kind moves when the view it stands for would read
differently, and not otherwise. And nothing about a pass moves a mark inside the
minute it was written in: the moment a stream speaks must not say when a station
heard its satellite, which is what the published window rounds off.

Marked ``integration`` by the directory hook in ``tests/conftest.py``.

Reference: docs/DECISIONS.md D-054, D-093, D-410.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

psycopg = pytest.importorskip("psycopg")

from meridian.api.live_feed import Kind, Marks  # noqa: E402
from meridian.api.public.live_marks import MarksReader  # noqa: E402
from meridian.reliability.config import ReliabilityConfig  # noqa: E402
from meridian.reliability.diagnosis import METHOD as DIAGNOSIS_METHOD  # noqa: E402
from meridian.reliability.watch_run import watched_under  # noqa: E402
from meridian.store.environment_samples import (  # noqa: E402
    NewEnvironmentSample,
    insert_environment_sample,
)
from meridian.store.ingest_records import (  # noqa: E402
    NewIngestRecord,
    insert_ingest_record,
)
from meridian.store.ingest_sources import (  # noqa: E402
    NewIngestSource,
    insert_ingest_source,
)
from meridian.store.loss_diagnoses import NewDiagnosis, insert_diagnosis  # noqa: E402
from meridian.store.receive_chain_warnings import (  # noqa: E402
    NewWarning,
    clear_warning,
    raise_warning,
)
from meridian.store.signal_baselines import NewBaseline, insert_baseline  # noqa: E402

pytestmark = pytest.mark.integration

CONFIG = ReliabilityConfig()
WATCH = watched_under(CONFIG)
MINUTE = datetime(2026, 12, 30, 12, 4, tzinfo=UTC)
WRITTEN = MINUTE + timedelta(seconds=20)
"""Twenty seconds into the minute: what no mark may give away before 12:05."""


@pytest.fixture
def rollback(conn: Any) -> Iterator[Any]:
    with conn.transaction(force_rollback=True):
        yield conn


@pytest.fixture
def marks_at(rollback: Any) -> Callable[[datetime], Marks]:
    """The marks at an instant, as a worker that had read nothing would see them."""

    def read(now: datetime) -> Marks:
        return MarksReader().read(rollback, now=now, config=CONFIG)

    return read


@pytest.fixture
def assignment(schedule_rows: Any, world: Any) -> str:
    """A scheduled pass long over, so that only what is written later counts."""
    station = schedule_rows.station("st_live")
    pass_id = schedule_rows.pass_(
        station, MINUTE - timedelta(hours=2), element_set_id=world.element_set
    )
    return str(schedule_rows.assignment("as_live", pass_id))


def moved(before: Marks, after: Marks) -> list[Kind]:
    return after.changed_since(before)


@pytest.mark.usefixtures("assignment")
def test_nothing_moves_while_nothing_is_written(
    marks_at: Callable[[datetime], Marks],
) -> None:
    assert moved(marks_at(MINUTE), marks_at(MINUTE + timedelta(seconds=55))) == []


def test_a_decode_is_not_told_before_the_minute_is_out(
    marks_at: Callable[[datetime], Marks],
    rollback: Any,
    schedule_rows: Any,
    assignment: str,
) -> None:
    before = marks_at(WRITTEN)
    schedule_rows.observation(assignment)
    rollback.execute(
        "update observations set submitted_at = %s where assignment_id = %s",
        (WRITTEN, assignment),
    )

    assert moved(before, marks_at(MINUTE + timedelta(seconds=59))) == []
    assert moved(before, marks_at(MINUTE + timedelta(seconds=60))) == [
        "passes",
        "events",
    ]


def test_a_diagnosed_loss_is_not_told_before_the_minute_is_out(
    marks_at: Callable[[datetime], Marks], rollback: Any, world: Any, assignment: str
) -> None:
    before = marks_at(WRITTEN)
    classification = world.classified(assignment, "station_unavailable")
    rollback.execute("update pass_classifications set classified_at = %s", (WRITTEN,))
    insert_diagnosis(
        rollback,
        NewDiagnosis(
            assignment_id=assignment,
            revision=None,
            observation_started_at=None,
            station_id="st_live",
            classification_id=classification,
            cause="undetermined",
            candidates=[],
            evidence={},
            method=DIAGNOSIS_METHOD,
            config_sha256=CONFIG.diagnosis.sha256(),
            verdict_method=None,
            simulated=True,
        ),
    )
    rollback.execute("update loss_diagnoses set computed_at = %s", (WRITTEN,))

    assert moved(before, marks_at(MINUTE + timedelta(seconds=59))) == []
    assert moved(before, marks_at(MINUTE + timedelta(seconds=60))) == [
        "passes",
        "events",
    ]


@pytest.mark.parametrize("what", ["classified", "revoked"])
def test_a_settled_or_withdrawn_pass_is_told_at_the_next_minute(
    marks_at: Callable[[datetime], Marks],
    rollback: Any,
    world: Any,
    assignment: str,
    what: str,
) -> None:
    before = marks_at(WRITTEN)
    if what == "classified":
        world.classified(assignment, "station_unavailable")
        rollback.execute(
            "update pass_classifications set classified_at = %s", (WRITTEN,)
        )
    else:
        rollback.execute(
            "insert into assignment_revocations"
            " (assignment_id, station_id, event, reason, at)"
            " values (%s, 'st_live', 'revoked', 'declined', %s)",
            (assignment, WRITTEN),
        )
    assert moved(before, marks_at(MINUTE + timedelta(seconds=59))) == []
    assert moved(before, marks_at(MINUTE + timedelta(seconds=60))) == ["passes"]


def test_a_scheduling_round_is_told_at_the_next_minute(
    marks_at: Callable[[datetime], Marks], rollback: Any
) -> None:
    before = marks_at(WRITTEN)
    rollback.execute(
        "insert into schedule_runs (run_id, decided_at, horizon_start, horizon_end,"
        " model_config, config_sha256, parameters, yield_source, solver,"
        " solver_version, status, objective, time_limit_s, runtime_s, stations,"
        " candidates, scheduled, skipped)"
        " values ('sr_live', %s, %s, %s, 'A', %s, '{}'::jsonb, 'elevation_proxy',"
        " 'highs', '1.0', 'optimal', 1.0, 10, 0.1, 1, 2, 2, 0)",
        (WRITTEN, WRITTEN, WRITTEN + timedelta(hours=6), bytes(32)),
    )
    assert moved(before, marks_at(MINUTE + timedelta(seconds=59))) == []
    assert moved(before, marks_at(MINUTE + timedelta(seconds=60))) == ["passes"]


@pytest.mark.parametrize("starts_after_s", [0, 1, 37, 59])
def test_a_pass_begins_and_ends_with_its_published_window(
    marks_at: Callable[[datetime], Marks],
    schedule_rows: Any,
    starts_after_s: int,
) -> None:
    """Wherever in 12:04 it truly starts, it is under way from 12:04:00 exactly."""
    start = MINUTE + timedelta(seconds=starts_after_s)
    station = schedule_rows.station("st_live")
    pass_id = schedule_rows.pass_(
        station, start, element_set_id=schedule_rows.satellite(), minutes=10
    )
    idle = marks_at(MINUTE - timedelta(seconds=1))
    schedule_rows.assignment("as_live", pass_id)
    published_end = MINUTE + timedelta(minutes=10 if starts_after_s == 0 else 11)

    assert moved(idle, marks_at(MINUTE - timedelta(seconds=1))) == []
    assert moved(idle, marks_at(MINUTE)) == ["passes"]
    assert moved(idle, marks_at(published_end - timedelta(seconds=1))) == ["passes"]
    assert moved(idle, marks_at(published_end)) == []


def test_one_reader_asks_about_passes_once_a_minute(
    rollback: Any, schedule_rows: Any, assignment: str
) -> None:
    reader = MarksReader()
    first = reader.read(rollback, now=MINUTE, config=CONFIG)
    schedule_rows.observation(assignment)
    rollback.execute(
        "update observations set submitted_at = %s", (MINUTE - timedelta(seconds=1),)
    )

    same = reader.read(rollback, now=MINUTE + timedelta(seconds=30), config=CONFIG)
    following = reader.read(rollback, now=MINUTE + timedelta(seconds=60), config=CONFIG)
    assert moved(first, same) == []
    assert moved(first, following) == ["passes", "events"]


@pytest.mark.usefixtures("assignment")
def test_a_station_moves_the_directory_when_it_goes_stale_not_at_each_heartbeat(
    marks_at: Callable[[datetime], Marks], rollback: Any
) -> None:
    def heard(at: datetime) -> None:
        rollback.execute(
            "update stations set last_heartbeat_at = %s where station_id = 'st_live'",
            (at,),
        )

    heard(MINUTE)
    online = marks_at(MINUTE)
    heard(MINUTE + timedelta(seconds=30))
    assert moved(online, marks_at(MINUTE + timedelta(seconds=30))) == []
    assert moved(online, marks_at(MINUTE + timedelta(hours=1))) == ["stations"]


def test_a_new_station_is_a_change_to_the_directory_and_the_feed(
    marks_at: Callable[[datetime], Marks], rollback: Any, schedule_rows: Any
) -> None:
    before = marks_at(MINUTE)
    schedule_rows.station("st_live")
    assert moved(before, marks_at(MINUTE)) == ["stations", "events"]

    rollback.execute(
        "update stations set deleted_at = now() where station_id = 'st_live'"
    )
    assert moved(before, marks_at(MINUTE)) == []


def test_a_new_element_set_moves_the_tracks(
    marks_at: Callable[[datetime], Marks], schedule_rows: Any
) -> None:
    before = marks_at(MINUTE)
    schedule_rows.satellite()
    assert moved(before, marks_at(MINUTE)) == ["tracks"]


def test_a_warning_raised_and_then_cleared_moves_twice(
    marks_at: Callable[[datetime], Marks], rollback: Any, schedule_rows: Any
) -> None:
    station = schedule_rows.station("st_live")
    chain = rollback.execute(
        "insert into station_capabilities (station_id, band, freq_min_hz,"
        " freq_max_hz, modes, polarisation, min_elevation_deg)"
        " values (%s, 'vhf', 137000000, 138000000, '{lrpt}', 'rhcp', 5)"
        " returning id",
        (station,),
    ).fetchone()[0]
    baseline = insert_baseline(
        rollback,
        NewBaseline(
            station_id=station,
            capability_id=chain,
            evidence="samples",
            bin_width_deg=10.0,
            bins=[{"elevation_deg": 10.0, "median_db": 4.0}],
            receptions=12,
            trained_from=MINUTE - timedelta(days=14),
            trained_until=MINUTE - timedelta(hours=1),
            method=WATCH.baseline_method,
            config_sha256=WATCH.baseline_sha256,
        ),
    )
    quiet = marks_at(MINUTE)
    warning = raise_warning(
        rollback,
        NewWarning(
            baseline_id=baseline,
            raised_at=MINUTE,
            shortfall_db=4.2,
            affected_bins=[{"elevation_deg": 10.0, "shortfall_db": 4.4}],
            evidence={},
            method=WATCH.watch_method,
            config_sha256=WATCH.watch_sha256,
        ),
    )
    assert warning is not None
    raised = marks_at(MINUTE)
    assert moved(quiet, raised) == ["events", "warnings"]

    clear_warning(rollback, warning, at=MINUTE + timedelta(seconds=5), shortfall_db=0.5)
    assert moved(raised, marks_at(MINUTE + timedelta(seconds=5))) == [
        "events",
        "warnings",
    ]


def test_a_new_condition_moves_the_conditions(
    marks_at: Callable[[datetime], Marks], rollback: Any
) -> None:
    insert_ingest_source(
        rollback,
        NewIngestSource(
            source_id="live_kp",
            source_class="space_weather",
            name="Live Kp",
            licence="US Government work",
            terms_url="https://example.invalid/kp",
            access_constraint="none",
            attribution_entry="Live Kp",
        ),
    )
    record = insert_ingest_record(
        rollback,
        NewIngestRecord(
            source_id="live_kp",
            original_identifier="live-1",
            source_version="served now",
            payload_kind="data",
            retrieved_at=MINUTE,
            sha256=bytes([9]) * 32,
            raw_path="live_kp/1",
            media_type="application/json",
            byte_count=64,
        ),
    )
    before = marks_at(MINUTE)
    insert_environment_sample(
        rollback,
        NewEnvironmentSample(
            record_id=record.record_id,
            source_id="live_kp",
            transformation_version="test-1",
            series_key="kp_index",
            content_sha256=bytes([9]) * 32,
            quantity="kp_index",
            value_unit="Kp (0-9)",
            observed_from=MINUTE - timedelta(hours=3),
            observed_to=MINUTE,
            published_at=MINUTE,
            published_basis="retrieved",
            product="test product",
            value=2.33,
            missing_reason=None,
            lat_deg=None,
            lon_deg=None,
        ),
    )
    assert moved(before, marks_at(MINUTE)) == ["conditions"]
