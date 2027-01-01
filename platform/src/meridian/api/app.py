"""The ASGI application.

Two surfaces, both mounted here: the MSP endpoints and the public read API. This
module is thin by rule — it wires things together and owns no decisions.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Header, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST
from psycopg import Connection
from psycopg_pool import ConnectionPool

from meridian import __version__
from meridian.api.basemap import basemap_directory, mount_basemap
from meridian.api.dashboard import dashboard_directory, mount_dashboard
from meridian.api.domain_collector import DomainCollector
from meridian.api.errors import install_error_handlers, no_such_endpoint_response
from meridian.api.imagery_files import router as imagery_files_router
from meridian.api.live_feed import LiveFeed
from meridian.api.msp import router as msp_router
from meridian.api.owner.errors import install_owner_errors
from meridian.api.owner.losses import router as owner_losses_router
from meridian.api.owner.maintenance import router as owner_maintenance_router
from meridian.api.owner.receptions import router as owner_receptions_router
from meridian.api.owner.reports import router as owner_reports_router
from meridian.api.owner.sessions import router as owner_router
from meridian.api.owner.station import router as owner_station_router
from meridian.api.public.live_stream import marks_source
from meridian.api.public.surface import router as public_router
from meridian.api.rate_limits import RateLimiter, RateLimitMiddleware
from meridian.api.request_limits import RequestSizeLimitMiddleware
from meridian.api.request_metrics import RequestMetricsMiddleware
from meridian.api.security_headers import SecurityHeadersMiddleware
from meridian.api.stopping import call_when_stopping
from meridian.config import Settings, load_settings
from meridian.metrics.access import is_metrics_scrape_authorised
from meridian.metrics.exposition import build_scrape_source, exposition
from meridian.store.invites import seed_bootstrap_invite
from meridian.store.pool import POOL_TIMEOUT_S, is_database_reachable, open_pool

__all__ = ["create_app"]

_log = logging.getLogger(__name__)


def _seed_bootstrap_invite(
    pool: ConnectionPool[Connection[tuple[object, ...]]], settings: Settings
) -> None:
    """Best-effort D-020 seeding: one invite from ``REGISTRATION_INVITE_TOKEN``.

    A database that is not reachable yet must not crash startup — the pool
    already opens without waiting (see :func:`open_pool`), and ``/healthz``
    exists to surface exactly this degradation. The next restart, and every
    heartbeat of ``/healthz`` in between, tries again.
    """
    try:
        with pool.connection(timeout=POOL_TIMEOUT_S) as conn:
            seed_bootstrap_invite(conn, token=settings.registration_invite_token)
    except (psycopg.Error, OSError):
        _log.warning("could not seed the bootstrap invite; will retry on next startup")


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Settings are loaded at startup, not import, so a misconfiguration fails
    # loudly with the process rather than silently at first request.
    settings = load_settings()
    app.state.settings = settings
    # Per process and per worker, and absent altogether with RATE_LIMITS=off,
    # which the settings refuse on a public deployment (D-202).
    app.state.rate_limiter = (
        RateLimiter(client_header=settings.client_address_header)
        if settings.rate_limits
        else None
    )

    # One pool for the process, opened here and closed on the way out. Before
    # this the health check opened a fresh connection per request, which is a TCP
    # connect, an authentication round trip and a teardown on the endpoint the
    # tunnel polls most often.
    app.state.pool = open_pool(settings)
    _seed_bootstrap_invite(app.state.pool, settings)
    app.state.live_feed = LiveFeed(marks_source(app))
    call_when_stopping(app.state.live_feed.close)
    try:
        yield
    finally:
        app.state.live_feed.close()
        # In a finally, so a startup failure further down still returns the
        # connections rather than leaving backends alive on the Pi until the
        # server times them out.
        app.state.pool.close()


def create_app() -> FastAPI:
    """Build the application.

    A factory rather than a module-level singleton so tests can construct an app
    against a different environment without reimporting the module.
    """
    app = FastAPI(
        title="Meridian",
        version=__version__,
        summary="Predictive scheduling and reliability for satellite ground stations.",
        lifespan=_lifespan,
    )

    # Ahead of everything but the request metrics, so an oversized body is
    # refused before routing, before validation and before anything allocates
    # it — which is what MSP §6's "before the body is parsed" and D-028's "ahead
    # of JSON parsing" require.
    app.add_middleware(RequestSizeLimitMiddleware)
    # Outside the size limit, so a flood of oversized requests is limited like
    # any other flood, and refused before its headers are even inspected for a
    # length (D-202).
    app.add_middleware(RateLimitMiddleware)
    # Added last, which makes it the outermost: a request refused before routing
    # is still a request the platform answered, and an operator watching 4xx
    # rates needs to see it (D-109).
    app.add_middleware(RequestMetricsMiddleware)
    # Outermost of ours, so every response the platform builds carries the
    # content-security policy and its companions, refusals before routing
    # included (D-208). No CORS middleware is added, deliberately: the
    # dashboard is same-origin, and no other origin may read the API.
    app.add_middleware(SecurityHeadersMiddleware)

    # Before the routes, so a failure inside one already leaves in MSP §6's shape
    # rather than in FastAPI's default 422 or a bare 500.
    install_error_handlers(app)
    app.include_router(msp_router)
    # The public read API (D-083). Mounted beside MSP rather than as a
    # sub-application: inside a `Mount`, `request.app` is the sub-application, and
    # every route's connection and settings dependencies read `app.state` (D-084).
    app.include_router(public_router)
    # The owner surface (D-382): its own errors, every answer no-store.
    install_owner_errors(app)
    app.include_router(owner_router)
    app.include_router(owner_station_router)
    app.include_router(owner_maintenance_router)
    app.include_router(owner_reports_router)
    app.include_router(owner_losses_router)
    app.include_router(owner_receptions_router)
    # A published scene's files, by an explicit route rather than a mount, so
    # nothing the directory holds is served unless its manifest lists it, and
    # no path outside the routes is claimed (D-091, D-376).
    app.include_router(imagery_files_router)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        """Liveness and dependency check.

        This is the endpoint the tunnel is pointed at first and the one the
        scheduled public-reachability check curls, so it must answer without
        authentication and without depending on any station having registered.
        """
        database_ok = is_database_reachable(app.state.pool)
        # dict[str, str], not dict[str, Any]. All three values are strings, and a
        # response body typed Any is a body whose shape nothing checks — which is
        # the case mypy's disallow_any_explicit exists to catch (D-044).
        body: dict[str, str] = {
            "status": "ok" if database_ok else "degraded",
            "version": __version__,
            "database": "ok" if database_ok else "unreachable",
        }
        return JSONResponse(body, status_code=200 if database_ok else 503)

    # The database-derived figures are read per scrape through the pool the
    # lifespan opens, which does not exist yet — hence the lookup, not the pool.
    scrape_source = build_scrape_source(
        [DomainCollector(lambda: getattr(app.state, "pool", None))]
    )

    @app.get("/metrics")
    def metrics(authorization: str | None = Header(default=None)) -> Response:
        """Prometheus scrape endpoint, for a caller holding the bearer token.

        Without a valid token this answers exactly as an unrouted path does
        (D-087): the endpoint's existence is not confirmed to anyone who cannot
        already read it. The reason is in the platform's log, which is where an
        operator debugging a scrape should be looking anyway.
        """
        if not is_metrics_scrape_authorised(
            authorization, app.state.settings.metrics_token
        ):
            return no_such_endpoint_response()
        return Response(exposition(scrape_source), media_type=CONTENT_TYPE_LATEST)

    # Last, so reading the routes top to bottom gives the API before the page
    # that consumes it. Order does not protect the API here — D-091 does, by
    # adding no catch-all for anything to shadow.
    mount_basemap(app, basemap_directory())
    mount_dashboard(app, dashboard_directory())

    return app


app = create_app()
