"""``/api/v1/live/stream`` as a browser meets it, from a real server process.

A server and a socket rather than a test client, for two reasons: a client that
collects a whole body before returning it never returns from this one, and what
matters most about a stream is what happens when the process is told to stop.

Marked ``msp_conformance`` by the directory hook in ``tests/conftest.py``.

Reference: docs/DECISIONS.md D-109, D-208, D-410.
"""

from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
import psycopg
import pytest

from meridian.api.live_feed import KINDS

STREAM = "/api/v1/live/stream"
START_S = 20.0
STOP_S = 4.0
"""Half the graceful timeout (``cli_serve``): a stream that held the process up
would take all eight seconds of it."""

STATION = "st_live_stream"


@dataclass
class Server:
    url: str
    process: subprocess.Popen[bytes]


@dataclass
class Message:
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def body(self) -> dict[str, object]:
        body: dict[str, object] = json.loads(self.fields["data"])
        return body


def _serve(database_url: str) -> Server:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [sys.executable, "-m", "meridian.cli", "serve"]
    process = subprocess.Popen(
        [*command, "--host", "127.0.0.1", "--port", str(port)],
        env=os.environ | {"DATABASE_URL": database_url, "API_WORKERS": "1"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return Server(f"http://127.0.0.1:{port}", process)


def _wait_until_up(server: Server) -> None:
    deadline = time.monotonic() + START_S
    while time.monotonic() < deadline:
        try:
            # Not /healthz, which waits for a database one of these tests lacks.
            httpx.get(f"{server.url}/msp/v0/time", timeout=2)
        except httpx.TransportError:
            time.sleep(0.1)
        else:
            return
    pytest.fail("the server did not start")


@pytest.fixture
def server(database_url: str) -> Iterator[Server]:
    started = _serve(database_url)
    try:
        _wait_until_up(started)
        yield started
    finally:
        started.process.kill()
        started.process.wait()


def _messages(response: httpx.Response) -> Iterator[Message]:
    """The stream's messages, split as the HTML standard splits them."""
    message = Message()
    for line in response.iter_lines():
        if line:
            name, _, value = line.partition(": ")
            message.fields[name] = value
        else:
            yield message
            message = Message()


def test_a_stream_opens_names_a_change_and_ends_with_the_server(
    server: Server, database_url: str
) -> None:
    with (
        httpx.stream("GET", server.url + STREAM, timeout=30) as response,
        psycopg.connect(database_url, autocommit=True) as conn,
    ):
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-store, no-transform"
        assert response.headers["x-accel-buffering"] == "no"
        assert "content-security-policy" in response.headers

        messages = _messages(response)
        assert next(messages).fields == {"retry": "5000"}
        first = next(messages)
        assert first.fields["event"] == "change"
        assert first.body["kinds"] == []

        try:
            conn.execute(
                "insert into stations (station_id, name, operator, lat_deg, lon_deg,"
                " alt_m, token_sha256, registration_key_sha256, simulated,"
                " simulator_run_id, seed) values (%s, 'live', 'tests', 12.97, 77.59,"
                " 920, %s, %s, true, 'run-live', 1)",
                (STATION, b"\xf1" * 32, b"\xf2" * 32),
            )
            change = next(one for one in messages if one.fields["event"] == "change")
        finally:
            conn.execute("delete from stations where station_id = %s", (STATION,))
        assert change.body["kinds"] == ["stations", "events"]
        assert re.search(r":\d\d:00Z$", str(change.body["at"]))
        assert set(change.body) == {"kinds", "at"}

        asked = time.monotonic()
        server.process.send_signal(signal.SIGTERM)
        assert all(one.fields["event"] != "error" for one in messages)
        server.process.wait(timeout=STOP_S)
        assert time.monotonic() - asked < STOP_S


def test_a_reader_with_an_old_id_is_told_what_to_read(server: Server) -> None:
    def first_with(last_id: str | None) -> Message:
        headers = {} if last_id is None else {"Last-Event-ID": last_id}
        with httpx.stream(
            "GET", server.url + STREAM, headers=headers, timeout=30
        ) as response:
            messages = _messages(response)
            next(messages)
            return next(messages)

    current = first_with(None).fields["id"]
    assert first_with(current).body["kinds"] == []

    stale = "00000000" + current[8:]
    assert first_with(stale).body["kinds"] == ["stations"]
    assert first_with("made-up").body["kinds"] == list(KINDS)


def test_a_stream_is_refused_when_the_database_is_not_there() -> None:
    server = _serve("postgresql://meridian:meridian@127.0.0.1:1/none")
    try:
        _wait_until_up(server)
        refused = httpx.get(server.url + STREAM, timeout=30)
    finally:
        server.process.kill()
        server.process.wait()

    assert refused.status_code == 503
    assert refused.json()["error"] == "unavailable"


def test_the_time_a_message_gives_is_the_present_minute(server: Server) -> None:
    before = datetime.now(UTC).replace(second=0, microsecond=0)
    with httpx.stream("GET", server.url + STREAM, timeout=30) as response:
        messages = _messages(response)
        next(messages)
        at = datetime.fromisoformat(str(next(messages).body["at"]))
    assert before <= at <= datetime.now(UTC)
