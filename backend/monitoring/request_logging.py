"""Compat shim — FastAPI request logging middleware lives in ``middleware.request_logging``.

``monitoring/`` holds logging setup only (architecture §2 / Phase 1.2).
"""
from middleware.request_logging import (  # noqa: F401
    API_ACCESS_LOGGER,
    ApiRequestLoggingMiddleware,
    _should_log_path,
)

__all__ = ["ApiRequestLoggingMiddleware", "_should_log_path", "API_ACCESS_LOGGER"]
