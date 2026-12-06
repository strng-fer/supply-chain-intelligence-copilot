"""Error envelope `{"error": {code, message, details, request_id}}` (CONTRACTS §5)."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.context import get_request_id
from app.core.logging import get_logger

log = get_logger("errors")

VALIDATION_ERROR = "VALIDATION_ERROR"
UNAUTHORIZED = "UNAUTHORIZED"
FORBIDDEN = "FORBIDDEN"
NOT_FOUND = "NOT_FOUND"
INVALID_TRANSITION = "INVALID_TRANSITION"
QUERY_REJECTED = "QUERY_REJECTED"
AI_UNAVAILABLE = "AI_UNAVAILABLE"
INTERNAL_ERROR = "INTERNAL_ERROR"

_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: UNAUTHORIZED,
    403: FORBIDDEN,
    404: NOT_FOUND,
    405: "METHOD_NOT_ALLOWED",
    409: INVALID_TRANSITION,
    422: VALIDATION_ERROR,
    503: "SERVICE_UNAVAILABLE",
    500: INTERNAL_ERROR,
}


class ApiError(Exception):
    """Raise anywhere in request handling to return the standard envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def validation_error(message: str, details: Any = None) -> ApiError:
    return ApiError(422, VALIDATION_ERROR, message, details)


def not_found(message: str = "Resource not found", details: Any = None) -> ApiError:
    return ApiError(404, NOT_FOUND, message, details)


def forbidden(message: str = "Insufficient role for this action", details: Any = None) -> ApiError:
    return ApiError(403, FORBIDDEN, message, details)


def unauthorized(message: str = "Authentication required") -> ApiError:
    return ApiError(401, UNAUTHORIZED, message, headers={"WWW-Authenticate": "Bearer"})


def invalid_transition(message: str, details: Any = None) -> ApiError:
    return ApiError(409, INVALID_TRANSITION, message, details)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None) or get_request_id()


def error_body(code: str, message: str, details: Any, request_id: str | None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details, "request_id": request_id}}


def _response(request: Request, status: int, code: str, message: str, details: Any = None,
              headers: dict[str, str] | None = None) -> JSONResponse:
    rid = _request_id(request)
    out_headers = dict(headers or {})
    if rid:
        out_headers["X-Request-ID"] = rid
    return JSONResponse(error_body(code, message, details, rid), status_code=status, headers=out_headers)


async def _api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    return _response(request, exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _STATUS_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else code.replace("_", " ").capitalize()
    return _response(request, exc.status_code, code, message, None, getattr(exc, "headers", None))


def _clean_validation_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Drop `input`/`ctx`: they may echo untrusted values or be non-serialisable.
    return [{"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
            for e in errors]


async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return _response(request, 422, VALIDATION_ERROR, "Request validation failed",
                     _clean_validation_errors(list(exc.errors())))


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error", exc_info=exc, extra={"path": request.url.path, "method": request.method})
    return _response(request, 500, INTERNAL_ERROR, "An unexpected error occurred", None)


def install_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
