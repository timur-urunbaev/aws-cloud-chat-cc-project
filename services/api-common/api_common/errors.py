"""Errors the API returns as `{code, message}`."""

import structlog
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api_common.error_texts import error_text

log = structlog.get_logger()


class ApiError(Exception):
    """`code` is a key of error_texts.py."""

    def __init__(
        self, status: int, code: str, language: str = "en", headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = error_text(code, language)
        self.headers = headers


async def handle_api_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, ApiError)  # noqa: S101 - registered only for ApiError
    return JSONResponse(
        {"code": error.code, "message": error.message}, status_code=error.status, headers=error.headers
    )


async def handle_invalid_request(request: Request, error: Exception) -> JSONResponse:
    """Without the input, which the default answer repeats."""
    assert isinstance(error, RequestValidationError)  # noqa: S101 - registered only for this
    log.info("invalid_request", errors=[{"loc": e["loc"], "type": e["type"]} for e in error.errors()])
    return await handle_api_error(request, ApiError(422, "invalid_request"))
