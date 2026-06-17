"""Structured logging helpers for consistent log context."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional


def log_info(
    logger: logging.Logger,
    message: str,
    *,
    extra: Optional[Dict[str, Any]] = None,
    **context: Any,
) -> None:
    logger.info(message, extra=_merge_extra(extra, context))


def log_warning(
    logger: logging.Logger,
    message: str,
    *,
    extra: Optional[Dict[str, Any]] = None,
    exc_info: bool = False,
    **context: Any,
) -> None:
    logger.warning(message, extra=_merge_extra(extra, context), exc_info=exc_info)


def log_error(
    logger: logging.Logger,
    message: str,
    *,
    extra: Optional[Dict[str, Any]] = None,
    exc_info: bool = True,
    **context: Any,
) -> None:
    logger.error(message, extra=_merge_extra(extra, context), exc_info=exc_info)


def _merge_extra(
    extra: Optional[Dict[str, Any]],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(extra or {})
    for key, value in context.items():
        if value is not None:
            merged[key] = value
    return merged
