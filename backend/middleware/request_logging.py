"""HTTP access logging for API routes (always visible in console)."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

API_ACCESS_LOGGER = logging.getLogger("api.access")

_SKIP_PREFIXES = (
    "/docs",
    "/redoc",
    "/openapi.json",
    "/favicon.ico",
    "/static/",
)


def _should_log_path(path: str) -> bool:
    if not path.startswith("/api/"):
        return False
    return not any(path.startswith(prefix) for prefix in _SKIP_PREFIXES)


class ApiRequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every /api/* request with method, path, status, and duration."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        if not _should_log_path(path):
            return await call_next(request)

        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]
        request.state.request_id = request_id
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            API_ACCESS_LOGGER.error(
                "%s %s -> EXCEPTION (%.1fms) [request_id=%s]",
                request.method,
                path,
                elapsed_ms,
                request_id,
            )
            raise

        elapsed_ms = (time.perf_counter() - started) * 1000.0
        status = response.status_code
        level = logging.INFO if status < 400 else logging.WARNING if status < 500 else logging.ERROR
        API_ACCESS_LOGGER.log(
            level,
            "%s %s -> %s (%.1fms) [request_id=%s]",
            request.method,
            path,
            status,
            elapsed_ms,
            request_id,
        )
        response.headers["X-Request-ID"] = request_id
        return response
