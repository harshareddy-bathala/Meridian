"""The owner surface's errors: the platform's two-field body, its own codes (D-382).

The same ``{"error", "message"}`` shape as MSP and the public API, from a table
of its own, as each surface keeps (D-084). Every answer is ``no-store``: an
owner's page is about one station, and no cache may keep it for the next reader.
"""

from __future__ import annotations

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from meridian.api.errors import error_body

__all__ = [
    "BAD_REQUEST",
    "NOT_FOUND",
    "NO_STORE",
    "OWNER_HEADER",
    "UNAUTHORIZED",
    "OwnerError",
    "install_owner_errors",
]

UNAUTHORIZED = "unauthorized"
BAD_REQUEST = "bad_request"
NOT_FOUND = "not_found"
STATUS_FOR_OWNER_CODE = {
    UNAUTHORIZED: HTTPStatus.UNAUTHORIZED,
    BAD_REQUEST: HTTPStatus.BAD_REQUEST,
    NOT_FOUND: HTTPStatus.NOT_FOUND,
}

NO_STORE = {"Cache-Control": "no-store", "Vary": "Cookie"}
"""On every owner answer, success or refusal."""

OWNER_HEADER = "X-Meridian-Owner"
"""Every change, sign-in included, must carry it. A form on another site cannot
set a custom header, and a script there cannot send one without a CORS preflight
this platform never grants, so a forged request fails even where a browser
ignored ``SameSite``."""


class OwnerError(Exception):
    """A refusal the owner surface can name."""

    def __init__(self, code: str, message: str) -> None:
        """Build one; ``message`` may be shown to the owner, never a secret."""
        if code not in STATUS_FOR_OWNER_CODE:
            raise ValueError(f"{code!r} is not an owner surface error code")
        super().__init__(message)
        self.code = code
        self.message = message


def install_owner_errors(app: FastAPI) -> None:
    """Answer an :class:`OwnerError` in the platform's shape, never stored."""

    @app.exception_handler(OwnerError)
    async def _handle(_request: Request, exc: Exception) -> JSONResponse:
        if not isinstance(exc, OwnerError):  # pragma: no cover — registered for it
            raise exc
        return JSONResponse(
            error_body(exc.code, exc.message),
            status_code=STATUS_FOR_OWNER_CODE[exc.code],
            headers=NO_STORE,
        )
