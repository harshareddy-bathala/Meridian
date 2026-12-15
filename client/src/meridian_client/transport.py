"""The station's HTTP transport to the platform.

One place that knows the base URL, the ``MSP-Version`` header, the timeouts and
the retry policy, so that no individual operation reimplements them. Every MSP
call a station makes goes through here.

It sits above ``httpx`` and below the operations. It **owns no protocol
semantics**: it does not know what a heartbeat is, does not interpret an
``error`` code beyond deciding whether retrying could help, and holds no station
state. Deciding what to do about a `401` belongs to the caller (D-024).

**The station never transmits**, and nothing here is an exception: this is an HTTP
client to one host, not a radio.

Reference: docs/MSP-SPEC.md §6, §7, §8; docs/DECISIONS.md D-004, D-024.
"""

from __future__ import annotations

import random
import time
from collections.abc import Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from meridian_client.clock import (
    ClockEstimate,
    estimate_clock_offset,
    parse_server_time,
)
from meridian_client.time_limit import DeadlineReached, TimeLimit

__all__ = [
    "MSP_VERSION",
    "DeadlineReached",
    "MspTransport",
    "ProtocolError",
    "RetryPolicy",
]

MSP_VERSION = "0.4"
"""The version this client speaks, sent on every request (MSP §7).

Sent rather than omitted even though the platform's rule accepts any minor within
a supported major: MSP §7 requires the header, and a client that relies on a
server being lenient is a client that breaks against a stricter one.

0.3 because this client can send MSP 0.3's reception evidence — the noise floor,
SNR samples and ``decode`` block (D-103, D-117) — as 0.2 was because it sends
`location_precision_decimals` (D-082). The bump is honesty about what is in the
body, not a demand: every field it names is optional and the minor is additive,
so this client still registers, heartbeats and reports against an older platform.

What an older platform does with the evidence is ignore it, silently, so the
platform is upgraded before the stations that send it (D-116).
"""

CONNECT_TIMEOUT_S = 5.0
"""How long to wait for the TCP connection alone.

Shorter than :data:`READ_TIMEOUT_S`, because the two failures are different: a
connection that has not been accepted in five seconds means the platform is down
or the tunnel is closed, and no amount of further waiting changes that. A request
already accepted may legitimately take longer to answer.
"""

READ_TIMEOUT_S = 10.0
"""Bounded so a hung platform cannot stall the station indefinitely.

Ten seconds is generous against a heartbeat that must complete inside D-030's
thirty-second poll interval, and short enough that a station discovers the
platform is unreachable in time to fall back on the work it already holds.
"""


class ProtocolError(Exception):
    """An MSP error response, carrying the stable code the platform returned.

    ``code`` is MSP §6's machine-readable field and the only one a caller may
    branch on. ``message`` is for the station's log and must never be parsed.
    """

    def __init__(self, status: int, code: str, message: str) -> None:
        """Build from a parsed MSP error body."""
        super().__init__(f"{code}: {message}")
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Bounded exponential backoff with jitter.

    Jitter is not decoration. Phase 3 runs fifty simulated stations, and a fleet
    that all retry on the same doubling schedule after a platform restart
    reconverges into a thundering herd on every subsequent failure — the outage
    then recurs on a fixed period and looks like a platform fault.
    """

    attempts: int = 4
    base_delay_s: float = 0.5
    max_delay_s: float = 8.0

    def delay_before(self, attempt: int) -> float:
        """Seconds to wait before ``attempt`` (1-based), with full jitter.

        Args:
            attempt: Which retry is about to be made, counting from 1.

        Returns:
            A delay in ``[0, min(max_delay_s, base * 2**(attempt-1))]``. Full
            jitter rather than a fixed backoff plus a small random term, because
            it is the variant that actually decorrelates a fleet.
        """
        ceiling = min(self.max_delay_s, self.base_delay_s * 2 ** (attempt - 1))
        # `random`, not `secrets`: this schedules a retry, it does not generate a
        # credential. Every token in this project comes from `secrets` instead.
        return random.uniform(0.0, ceiling)


UNAUTHORIZED = "unauthorized"
"""MSP §6's code for a token that is missing, unknown or revoked.

Named beside the statuses below because it is the counterpart to them: those say
what is worth trying again, and this is the one answer a station must never
retry. What a caller *does* about it — stop, and tell the operator — is the
caller's decision (D-024).
"""

# 429 and 5xx are worth retrying; a 4xx is the station's fault and will fail again
# identically. MSP §6 says a station receiving 401 stops rather than looping — a
# revoked token retried every thirty seconds by fifty stations is a denial of
# service the network inflicts on itself (D-024).
RETRIABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


class MspTransport:
    """Sends MSP requests to one platform.

    Args:
        base_url: Platform root, e.g. ``http://localhost:8000``.
        bearer_token: Station credential, or ``None`` before registration. The
            time endpoint is unauthenticated, so a station that has lost its
            token can still construct this and establish a clock offset (MSP §8).
        retry: Backoff policy for transport failures and retriable statuses.
        http_transport: Where the bytes actually go. Defaults to a real network
            connection; a test supplies one that reaches the platform in-process
            instead, so the headers, the retries and the error handling under
            test are the ones a station really uses rather than a rehearsal of
            them.
    """

    def __init__(
        self,
        base_url: str,
        *,
        bearer_token: str | None = None,
        retry: RetryPolicy | None = None,
        http_transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Open a client against ``base_url``."""
        self._retry = retry or RetryPolicy()
        self._limit = TimeLimit()
        headers = {"MSP-Version": MSP_VERSION}
        if bearer_token is not None:
            # MSP §3 fixes the form: one space, and the scheme spelled `Bearer`.
            headers["Authorization"] = f"Bearer {bearer_token}"
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=httpx.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
            transport=http_transport,
        )

    def time_limit(self, seconds: float | None) -> AbstractContextManager[None]:
        """Finish every request made inside the block within ``seconds``, or give up.

        Each attempt's timeouts are cut to the time left, a backoff is cut
        short, and an attempt with nothing left is not made. The station loop
        uses it to be free by its next capture edge (D-285). ``None`` adds no
        bound.
        """
        return self._limit.within(seconds)

    def close(self) -> None:
        """Release the underlying connection pool."""
        self._client.close()

    def __enter__(self) -> MspTransport:
        """Enter a context managing this transport's connections."""
        return self

    def __exit__(self, *_exc_info: object) -> None:
        """Close on the way out, whether or not the body raised."""
        self.close()

    def server_time(self) -> ClockEstimate:
        """Query ``GET /msp/v0/time`` and estimate this station's clock offset.

        The station's own send and receive instants are read from its clock
        either side of the request, which is the whole point: the estimate is of
        *this* clock against the platform's, so both ends must come from here.

        Returns:
            The offset and its 1σ uncertainty, in D-025's sign convention.

        Raises:
            ProtocolError: If the platform returned an MSP error body.
            httpx.HTTPError: If the platform could not be reached after the
                retry policy was exhausted.
        """
        sent_at = datetime.now(UTC)
        response = self._get("/msp/v0/time")
        received_at = datetime.now(UTC)

        server_time = parse_server_time(response.json()["server_time"])
        return estimate_clock_offset(sent_at, received_at, server_time)

    def post_json(self, path: str, body: Mapping[str, object]) -> httpx.Response:
        """POST ``body`` as JSON to ``path``, with the same retry policy as a read.

        Args:
            path: Endpoint path below the base URL, e.g. ``/msp/v0/register``.
            body: The request object. Serialised by ``httpx``; nothing here
                inspects it, because this class holds no protocol semantics.

        Returns:
            The successful response, for the caller to parse.

        Raises:
            ProtocolError: The platform returned an MSP error, or exhausted the
                retry policy while returning retriable ones.
            httpx.HTTPError: The platform could not be reached after the retry
                policy was exhausted.

        Note:
            **Retried on the same terms as a GET, which is safe only because
            every MSP write is idempotent.** ``register`` is made so by the
            registration key it carries (D-023), ``heartbeat`` states current
            holdings rather than announcing a change (D-003), and
            ``observations`` is keyed on its assignment and revision (D-015).
            A protocol without those properties could not reuse this loop.
        """
        return self._send("POST", path, body)

    def heartbeat(self, body: Mapping[str, object]) -> dict[str, object]:
        """Send one MSP §4.2 heartbeat and return the decoded response.

        Args:
            body: A body from ``meridian_client.heartbeat.build_heartbeat_body``.
                Not built here — this class holds no protocol semantics, and a
                transport that knew what a heartbeat was would be the place every
                later protocol change had to be made twice.

        Returns:
            The response object, for ``parse_heartbeat_response`` to read.

        Raises:
            ProtocolError: The platform returned an MSP error. ``unauthorized``
                means stop and tell the operator, never retry and never
                re-register (D-024).
            httpx.HTTPError: The platform could not be reached. The caller keeps
                executing the work it already holds — a heartbeat is how a
                station reports, not how it decides what to do.
        """
        response = self.post_json("/msp/v0/heartbeat", body)
        decoded = response.json()
        return dict(decoded)

    def observations(self, body: Mapping[str, object]) -> dict[str, object]:
        """Submit one MSP §4.4 observation and return the decoded acknowledgement.

        Args:
            body: A body from
                ``meridian_client.observation_message.build_observation_body``,
                or one read back unchanged from the upload queue.

        Returns:
            The acknowledgement object, for ``parse_observation_ack`` to check.

        Raises:
            ProtocolError: The platform returned an MSP error. ``malformed``,
                ``not_owner`` and ``unknown_assignment`` are permanent and the
                payload should be set aside rather than retried; ``unauthorized``
                means stop and tell the operator (D-024).
            httpx.HTTPError: The platform could not be reached. The caller leaves
                the observation queued — it is on disk, and the next tick will
                try again with the original timestamps intact (MSP §6).
        """
        response = self.post_json("/msp/v0/observations", body)
        decoded = response.json()
        return dict(decoded)

    def put_product(self, sha256: str, content: bytes) -> dict[str, object]:
        """Send one declared product's bytes under MSP §4.5 (0.4).

        Args:
            sha256: The product's hash, lowercase hex, as it was declared.
            content: Its bytes, exactly.

        Returns:
            The acknowledgement, ``{"sha256": ..., "size_bytes": ...}``, whether
            the platform stored the bytes now or already held them.

        Raises:
            ProtocolError: ``unknown_product`` and ``hash_mismatch`` are final for
                this product; ``unauthorized`` means stop (D-024).
            httpx.HTTPError: The platform could not be reached.

        Note:
            Retried on the same terms as everything else, which is safe because
            the product is named by its hash: a resend changes nothing (D-392).
        """
        response = self._send(
            "PUT",
            f"/msp/v0/products/{sha256}",
            None,
            content=content,
        )
        return dict(response.json())

    def _get(self, path: str) -> httpx.Response:
        """GET ``path``, retrying transport failures and retriable statuses."""
        return self._send("GET", path, None)

    def _send(
        self,
        method: str,
        path: str,
        body: Mapping[str, object] | None,
        *,
        content: bytes | None = None,
    ) -> httpx.Response:
        """One request, retried under the policy, returning the first success."""
        last_error: Exception | None = None
        for attempt in range(1, self._retry.attempts + 1):
            timeout = self._limit.attempt_timeout(
                READ_TIMEOUT_S, CONNECT_TIMEOUT_S, last_error
            )
            try:
                if content is None:
                    response = self._client.request(
                        method, path, json=body, timeout=timeout
                    )
                else:
                    response = self._client.request(
                        method, path, content=content, headers=_OCTETS, timeout=timeout
                    )
            except httpx.HTTPError as exc:
                last_error = exc
            else:
                if response.status_code not in RETRIABLE_STATUSES:
                    _raise_for_msp_error(response)
                    return response
                # The platform's own code, not a token invented here. MSP §6
                # makes `error` the only field a caller may branch on, and a 429
                # arrives carrying `rate_limited` — so a station whose retries
                # are exhausted can still tell being throttled apart from a
                # platform fault, which are different things to do next.
                last_error = _msp_error(response)
            if attempt < self._retry.attempts:
                _sleep(min(self._retry.delay_before(attempt), self._limit.remaining()))
        raise last_error if last_error else RuntimeError("unreachable")


_OCTETS = {"Content-Type": "application/octet-stream"}


def _sleep(seconds: float) -> None:
    """Indirection so a test can run the retry path without waiting."""
    time.sleep(seconds)


def _msp_error(response: httpx.Response) -> ProtocolError:
    """Read an error response into a :class:`ProtocolError`, MSP-shaped or not."""
    # MSP §6 guarantees the two-field shape, but a proxy or a tunnel can return
    # its own HTML error page — so a body that is not MSP's shape is reported as
    # a server_error rather than crashing on a missing key.
    try:
        body = response.json()
        code = str(body["error"])
        message = str(body["message"])
    except (ValueError, KeyError, TypeError):
        code, message = "server_error", response.text[:200]
    return ProtocolError(response.status_code, code, message)


def _raise_for_msp_error(response: httpx.Response) -> None:
    """Turn an MSP error body into a raised :class:`ProtocolError`."""
    if response.status_code < httpx.codes.BAD_REQUEST:
        return
    raise _msp_error(response)
