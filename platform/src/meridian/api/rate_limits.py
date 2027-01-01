"""Per-endpoint rate limits in the process (D-202).

MSP's heartbeat and observations are limited by the station's bearer token, so a
station is one caller wherever its requests come from. Every MSP request and
every public API request is also limited by the caller's address, which bounds
anyone rotating tokens. The station planner, which searches orbits for every
place it is asked about, has a stricter bucket of its own beside that (D-370).
The owner surface has a bucket per caller, and sign-in a stricter one (D-382).
A scene's files under ``/imagery/`` draw on a looser bucket instead of the
public one, because one viewer asks for dozens of tiles at once (D-376).
``/``, ``/assets/``, ``/healthz`` and ``/metrics`` are not limited.

A refused request is answered before routing, with MSP §6's ``rate_limited`` on
an MSP path or the public API's ``rate_limited`` on ``/api/v1``, and a
``Retry-After`` header. Like :mod:`meridian.api.request_limits`, this reads the
request line and headers only, never the body, and touches no database: a token
is limited whether or not it is valid, which is what spares the lookup.

The limiter is built by the application's lifespan from ``Settings`` and read
from ``app.state`` per request, so a process with ``RATE_LIMITS=off`` — or a
test that never started the lifespan — has none and passes everything through.

Reference: docs/MSP-SPEC.md §6; docs/DECISIONS.md D-051, D-088, D-202, D-370,
D-376.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Iterable
from typing import cast

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from meridian.api.errors import RATE_LIMITED, error_response, public_error_response
from meridian.api.owner.errors import NO_STORE
from meridian.api.public.envelope import RATE_LIMITED as PUBLIC_RATE_LIMITED
from meridian.api.public.envelope import is_public_surface
from meridian.api.token_bucket import BucketStore, Clock, Rate, retry_after_s

__all__ = [
    "HEARTBEAT_RATE",
    "IMAGERY_FILES_RATE",
    "MSP_CLIENT_RATE",
    "OBSERVATIONS_RATE",
    "OWNER_CLIENT_RATE",
    "PLAN_CLIENT_RATE",
    "PRODUCTS_RATE",
    "PUBLIC_CLIENT_RATE",
    "SIGN_IN_RATE",
    "RateLimitMiddleware",
    "RateLimiter",
    "client_address",
]

_log = logging.getLogger(__name__)

HEARTBEAT_RATE = Rate(capacity=6, per_second=1 / 10)
"""Per bearer token. MSP §4.2's 30 s heartbeat is 2 a minute; 6 allows retries."""

OBSERVATIONS_RATE = Rate(capacity=20, per_second=1 / 6)
"""Per bearer token. A queue flushed after an outage drains at 10 a minute."""

PRODUCTS_RATE = Rate(capacity=30, per_second=1 / 4)
"""Per bearer token, for product uploads (D-392). A pass gives a handful of
products; thirty at once and one every four seconds drains a day's backlog."""

MSP_CLIENT_RATE = Rate(capacity=300, per_second=10)
"""Per client. A 50-station simulated fleet on one host fits inside it."""

PUBLIC_CLIENT_RATE = Rate(capacity=50, per_second=5)
"""Per client on ``/api/v1``: the edge rule's own 50 per 10 s (D-088)."""

PLAN_CLIENT_RATE = Rate(capacity=6, per_second=1 / 10)
"""Per client on ``/api/v1/plan``, as well as the public bucket. A new place
costs a search of every satellite, under a second each, where any other
read costs a query. Six places at once, then one every ten seconds:
more than a person trying places on a map, and far less than a script
walking the globe (D-370)."""

OWNER_CLIENT_RATE = Rate(capacity=60, per_second=1)
"""Per client on ``/owner/``: a person on their own station's page (D-382)."""

SIGN_IN_RATE = Rate(capacity=5, per_second=1 / 60)
"""Per client on owner sign-in, beside the owner bucket. Guessing a key is
hopeless at any rate; this bounds what each wrong guess costs, a key lookup."""

_OWNER_PREFIX = "/owner/"
_SIGN_IN_PATH = "/owner/v1/session"

IMAGERY_FILES_RATE = Rate(capacity=200, per_second=50)
"""Per client on ``/imagery/``, instead of the public bucket. A viewer opening
a scene asks for a few dozen tiles at once and more as it is panned; two
hundred at once, then fifty a second, covers a reader and bounds a script.
Each file is hashed as it is served, which is the work this bounds (D-376)."""

_PLAN_PATH = "/api/v1/plan"
_IMAGERY_PREFIX = "/imagery/"

_MSP_PREFIX = "/msp/"
_TOKEN_ENDPOINTS = {"/heartbeat": "heartbeat", "/observations": "observations"}
_PRODUCTS_PATH_PART = "/products/"
_BEARER = b"bearer "
_UNKNOWN_CLIENT = "unknown"


class RateLimiter:
    """D-202's four, the planner's, imagery's, the owner's two and products'."""

    def __init__(
        self, *, clock: Clock = time.monotonic, client_header: str = ""
    ) -> None:
        """Create empty buckets.

        Args:
            clock: Seconds, monotonic. A test passes a variable.
            client_header: Lower-cased name of the header that carries the
                caller's address, or empty to use the peer address.
        """
        self._client_header = client_header
        self.stores = {
            "heartbeat": BucketStore(HEARTBEAT_RATE, clock=clock),
            "observations": BucketStore(OBSERVATIONS_RATE, clock=clock),
            "products": BucketStore(PRODUCTS_RATE, clock=clock),
            "msp": BucketStore(MSP_CLIENT_RATE, clock=clock),
            "public": BucketStore(PUBLIC_CLIENT_RATE, clock=clock),
            "plan": BucketStore(PLAN_CLIENT_RATE, clock=clock),
            "owner": BucketStore(OWNER_CLIENT_RATE, clock=clock),
            "sign_in": BucketStore(SIGN_IN_RATE, clock=clock),
            "imagery_files": BucketStore(IMAGERY_FILES_RATE, clock=clock),
        }

    def admit(self, scope: Scope) -> float:
        """Take a token for this request; return 0, or the seconds to wait.

        A request draws on one to three buckets, and takes from them only when
        every one of them has a token, so a refused request costs nothing.
        """
        charges = self._charges(scope)
        wait_s = max(
            (self.stores[name].wait_s(key) for name, key in charges), default=0.0
        )
        if wait_s > 0:
            return wait_s
        for name, key in charges:
            self.stores[name].take(key)
        return 0.0

    def _charges(self, scope: Scope) -> list[tuple[str, str]]:
        path = cast(str, scope["path"])
        headers = _headers(scope)
        if path.startswith(_IMAGERY_PREFIX):
            return [("imagery_files", client_address(scope, self._client_header))]
        if is_public_surface(path) or path.startswith(_OWNER_PREFIX):
            client = client_address(scope, self._client_header)
            return _client_charges(path, scope, client)
        if not path.startswith(_MSP_PREFIX):
            return []
        charges = [("msp", client_address(scope, self._client_header))]
        endpoint = _token_endpoint(path)
        token = _bearer_token(headers)
        if endpoint is not None and token is not None:
            # The hash, never the token: this process then holds no credential
            # it did not already have (D-202).
            charges.append((endpoint, hashlib.sha256(token).hexdigest()))
        return charges


def client_address(scope: Scope, client_header: str) -> str:
    """Who is asking, as every limit counts callers.

    Args:
        scope: The request's ASGI scope.
        client_header: Lower-cased name of the header that carries the caller's
            address, or empty to use the peer address (D-206).
    """
    if client_header:
        wanted = client_header.encode("latin-1")
        for name, value in _headers(scope):
            if name == wanted and value.strip():
                return value.split(b",")[0].strip().decode("latin-1")
    peer = scope.get("client")
    if peer is None:
        return _UNKNOWN_CLIENT
    return cast(str, peer[0])


def _client_charges(path: str, scope: Scope, client: str) -> list[tuple[str, str]]:
    """The buckets a public or owner request takes from, all keyed by caller."""
    if path == _PLAN_PATH:
        return [("public", client), ("plan", client)]
    if path == _SIGN_IN_PATH and scope.get("method") == "POST":
        return [("owner", client), ("sign_in", client)]
    return [("owner" if path.startswith(_OWNER_PREFIX) else "public", client)]


def _token_endpoint(path: str) -> str | None:
    """Which per-token bucket an MSP path draws on, if any."""
    if _PRODUCTS_PATH_PART in path:
        return "products"
    for suffix, name in _TOKEN_ENDPOINTS.items():
        if path.endswith(suffix):
            return name
    return None


def _headers(scope: Scope) -> list[tuple[bytes, bytes]]:
    return cast(list[tuple[bytes, bytes]], scope["headers"])


def _bearer_token(headers: Iterable[tuple[bytes, bytes]]) -> bytes | None:
    for name, value in headers:
        if name == b"authorization" and value[: len(_BEARER)].lower() == _BEARER:
            return value[len(_BEARER) :].strip()
    return None


def _refusal(path: str, wait_s: float) -> JSONResponse:
    seconds = retry_after_s(wait_s)
    message = f"Too many requests; retry after {seconds} s."
    if is_public_surface(path):
        response = public_error_response(PUBLIC_RATE_LIMITED, message)
    elif path.startswith(_OWNER_PREFIX):
        response = error_response(RATE_LIMITED, message)
        response.headers.update(NO_STORE)
    else:
        response = error_response(RATE_LIMITED, message)
    response.headers["Retry-After"] = str(seconds)
    return response


class RateLimitMiddleware:
    """Refuses a request whose buckets are empty, before anything else runs."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap ``app``, which is called only for requests the limiter admits."""
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve one request, or refuse it with 429."""
        limiter = _limiter(scope)
        if scope["type"] != "http" or limiter is None:
            await self._app(scope, receive, send)
            return
        wait_s = limiter.admit(scope)
        if wait_s == 0:
            await self._app(scope, receive, send)
            return
        path = cast(str, scope["path"])
        _log.debug("rate limited a request to %s for %.1f s", path, wait_s)
        await _refusal(path, wait_s)(scope, receive, send)


def _limiter(scope: Scope) -> RateLimiter | None:
    """The application's limiter, set by its lifespan, or ``None``."""
    app = scope.get("app")
    state = getattr(app, "state", None)
    limiter = getattr(state, "rate_limiter", None)
    return limiter if isinstance(limiter, RateLimiter) else None
