"""The recording process is a stand-in. No test needs a radio or a real pass."""

from __future__ import annotations

import hashlib
import os
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from meridian_client.assignment_message import Assignment, ElementSet
from meridian_client.credentials import StationCredentials
from meridian_client.reception import rtl_sdr
from meridian_client.reception.protocols import (
    CapturePlan,
    CaptureRefusedError,
    StationClocks,
)
from meridian_client.reception.rtl_sdr import RtlSdrReceiver
from meridian_client.station_config import (
    ConfigError,
    StationPaths,
    load_station_config,
)
from meridian_client.station_wiring import build_executor, build_receiver

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
SAMPLES = b"\x80\x7f" * 1024
START = """
import os, signal, sys, time
from pathlib import Path
assert sys.argv[1:] == ['-f','137900000','-s','1024000','-']
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
print('Sampling at 1024000 S/s.', file=sys.stderr)
print('Tuned to 137900000 Hz.', file=sys.stderr)
"""
WRITE = "os.write(1, Path(os.environ['SIMULATED_PASS']).read_bytes())\n"
WAIT = "signal.pause()\n"


def stand_in(tmp_path, monkeypatch, body):
    executable = tmp_path / "rtl_sdr"
    executable.write_text(f"#!{sys.executable}\n{body}")
    executable.chmod(0o700)
    source = tmp_path / "simulated.u8"
    source.write_bytes(SAMPLES)
    monkeypatch.setenv("SIMULATED_PASS", str(source))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])


@pytest.fixture
def plan(tmp_path):
    return CapturePlan(
        "as_1",
        "norad:57166",
        137_900_000,
        "lrpt",
        NOW,
        NOW + timedelta(minutes=9),
        tmp_path / "a capture; with spaces",
    )


def test_tuning_flow_stop_and_sample_timing(tmp_path, monkeypatch, plan):
    stand_in(tmp_path, monkeypatch, START + WRITE + WAIT)
    config = tmp_path / "station.toml"
    config.write_text('[receiver]\nkind = "rtl_sdr"\n')
    station = load_station_config(config)
    assert station.disk.bytes_per_second == 2_048_000
    receiver = build_receiver(station, StationClocks(wall=lambda: NOW))
    assert receiver.hears_the_sky and not receiver.alive()
    tuning = receiver.start(plan)
    try:
        assert receiver.alive()
        assert tuning.sample_format == "u8" and tuning.gain_db is None
        assert tuning.centre_freq_hz == plan.centre_freq_hz
        assert tuning.sample_rate_hz == 1_024_000
        assert tuning.recording_path.read_bytes() == SAMPLES
        with pytest.raises(CaptureRefusedError, match="already"):
            receiver.start(plan)
    finally:
        recorded = receiver.stop()
    assert not receiver.alive() and not recorded.interrupted
    assert recorded.sample_count == 1024
    assert recorded.stopped_at == NOW
    assert recorded.first_sample_at == NOW - timedelta(milliseconds=1)
    with pytest.raises(RuntimeError):
        receiver.stop()
    with pytest.raises(FileExistsError):
        receiver.start(plan)
    assert recorded.path.read_bytes() == SAMPLES


@pytest.mark.parametrize(
    "body",
    [
        "raise SystemExit(1)",
        START + WAIT,
        START.replace("137900000 Hz", "137100000 Hz") + WRITE + WAIT,
        START.replace("1024000 S/s", "2000000 S/s") + WRITE + WAIT,
    ],
)
def test_refuses_no_flow_or_unconfirmed_tuning(tmp_path, monkeypatch, plan, body):
    stand_in(tmp_path, monkeypatch, body)
    monkeypatch.setattr(rtl_sdr, "_START_TIMEOUT_S", 0.3)
    receiver = RtlSdrReceiver(StationClocks())
    with pytest.raises(CaptureRefusedError):
        receiver.start(plan)
    assert not receiver.alive()


def test_missing_program_cannot_claim_listening(tmp_path, monkeypatch, plan):
    monkeypatch.setenv("PATH", str(tmp_path))
    receiver = RtlSdrReceiver(StationClocks())
    with pytest.raises(FileNotFoundError):
        receiver.start(plan)
    assert not receiver.alive()


def test_child_dies_mid_pass(tmp_path, monkeypatch, plan):
    stand_in(
        tmp_path,
        monkeypatch,
        START
        + WRITE
        + """
while not Path("finish").exists():
    time.sleep(0.01)
""",
    )
    receiver = RtlSdrReceiver(StationClocks())
    receiver.start(plan)
    try:
        (plan.folder / "finish").touch()
        deadline = time.monotonic() + 2
        while receiver.alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not receiver.alive()
    finally:
        result = receiver.stop()
    assert result.interrupted and result.sample_count == 1024


def test_stalled_child_is_not_listening(tmp_path, monkeypatch, plan):
    stand_in(tmp_path, monkeypatch, START + WRITE + WAIT)
    seconds = 0
    receiver = RtlSdrReceiver(StationClocks(monotonic=lambda: seconds))
    receiver.start(plan)
    try:
        seconds = 10
        assert not receiver.alive()
    finally:
        recording = receiver.stop()
    assert recording.interrupted


@pytest.mark.parametrize(
    "extra", ["signal.signal(signal.SIGINT, signal.SIG_IGN)\n", "os.write(1, b'x')\n"]
)
def test_kill_or_partial_sample_is_interrupted(tmp_path, monkeypatch, plan, extra):
    monkeypatch.setattr(rtl_sdr, "_STOP_GRACE_S", 0.2)
    stand_in(tmp_path, monkeypatch, START + extra + WRITE + WAIT)
    receiver = RtlSdrReceiver(StationClocks())
    receiver.start(plan)
    result = receiver.stop()
    assert result.interrupted
    assert result.sample_count == 1024


def test_disk_guard_follows_actual_raw_byte_rate(tmp_path):
    path = tmp_path / "station.toml"
    body = '[receiver]\nkind = "rtl_sdr"\nsample_rate_hz = 2048000\n'
    path.write_text(body)
    assert load_station_config(path).disk.bytes_per_second == 4_096_000
    path.write_text(body + "[disk]\nbytes_per_second = 2048000\n")
    with pytest.raises(ConfigError, match="4096000"):
        load_station_config(path)
    path.write_text(body + "[receiver.recordings]\n")
    with pytest.raises(ConfigError, match="replay recordings"):
        load_station_config(path)


def stand_in_satdump(tmp_path, monkeypatch):
    program = tmp_path / "satdump"
    program.write_text(
        f"#!{sys.executable}\n"
        + """
import os, sys
from pathlib import Path
assert sys.argv[1:4] == ['pipeline', 'meteor_m2-x_lrpt', 'baseband']
assert Path(sys.argv[4]).read_bytes() == Path(os.environ['SIMULATED_PASS']).read_bytes()
assert sys.argv[6:] == ['--samplerate', '1024000', '--baseband_format', 'cu8']
(Path(sys.argv[5]) / 'dataset.json').write_bytes(b'{"simulated": true}')
"""
    )
    program.chmod(0o700)
    monkeypatch.setenv(
        "PATH", os.environ["PATH"] + os.pathsep + str(Path(sys.executable).parent)
    )


def test_simulated_capture_through_installed_wrapper(tmp_path, monkeypatch):
    """The example's supervisor, real wrapper and store with two fake programs."""
    stand_in(tmp_path, monkeypatch, START + WRITE + WAIT)
    stand_in_satdump(tmp_path, monkeypatch)
    example = (
        Path(__file__).resolve().parents[2] / "deploy/station/station.toml.example"
    )
    installed = load_station_config(example)
    config = replace(
        installed,
        paths=StationPaths.under(tmp_path / "state"),
        disk=replace(installed.disk, free_bytes=lambda _: 4 * 1024**3),
    )
    executor = build_executor(
        config,
        StationCredentials("st_7fa3c1", "test", "test", 30, simulated=True),
        StationClocks(wall=lambda: NOW),
    )
    assignment = Assignment(
        "as_1",
        "norad:57166",
        NOW - timedelta(milliseconds=1),
        NOW,
        137_900_000,
        "lrpt",
        40,
        None,
        ElementSet(NOW, "1", "2"),
        0,
        1,
    )
    executor.begin(assignment)
    try:
        assert executor.status(assignment).state == "listening"
    finally:
        executor.end(assignment)
    deadline = time.monotonic() + 5
    results = executor.take_completed()
    while not results and time.monotonic() < deadline:
        time.sleep(0.01)
        results = executor.take_completed()
    (result,) = results
    # The catalogue alone says nothing about frame counts or signal detection.
    assert result.outcome == "aborted"
    assert result.decode is not None and result.decode.frames_decoded is None
    assert result.signal is None
    (product,) = result.products
    content = b'{"simulated": true}'
    digest = hashlib.sha256(content).hexdigest()
    assert product == {
        "kind": "dataset",
        "sha256": digest,
        "size_bytes": len(content),
        "uri": f"station:products/{digest}",
    }
    assert (config.paths.products / digest).read_bytes() == content


SLOW_CONFIRM = """
import os, signal, sys, time
from pathlib import Path
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
os.write(1, Path(os.environ['SIMULATED_PASS']).read_bytes())
time.sleep(0.4)
print('Sampling at 1024000 S/s.', file=sys.stderr, flush=True)
print('Tuned to 137900000 Hz.', file=sys.stderr, flush=True)
signal.pause()
"""


@pytest.mark.parametrize("split_line", [False, True])
def test_confirmations_that_follow_the_samples_are_waited_for(
    tmp_path, monkeypatch, plan, split_line
):
    """A slow host may write samples before rtl_sdr's two lines reach the log."""
    body = SLOW_CONFIRM
    if split_line:
        body = body.replace(
            "print('Tuned to 137900000 Hz.'",
            "os.write(2, b'Tuned to 1379')\ntime.sleep(0.2)\nprint('00000 Hz.'",
        )
    stand_in(tmp_path, monkeypatch, body)
    receiver = RtlSdrReceiver(StationClocks())

    tuning = receiver.start(plan)
    try:
        assert receiver.alive()
        assert tuning.centre_freq_hz == plan.centre_freq_hz
    finally:
        receiver.stop()


def test_a_contradicting_tune_is_refused_without_waiting_out_the_deadline(
    tmp_path, monkeypatch, plan
):
    stand_in(
        tmp_path,
        monkeypatch,
        START.replace("137900000 Hz", "137100000 Hz") + WRITE + WAIT,
    )
    monkeypatch.setattr(rtl_sdr, "_START_TIMEOUT_S", 10.0)
    receiver = RtlSdrReceiver(StationClocks())
    began = time.monotonic()

    with pytest.raises(CaptureRefusedError):
        receiver.start(plan)

    assert time.monotonic() - began < 5.0
