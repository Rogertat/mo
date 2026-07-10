from __future__ import annotations

import functools
import inspect
import logging
from typing import Any, Callable, TypeVar

from fastapi import HTTPException

F = TypeVar("F", bound=Callable[..., Any])


def route_errors(detail_prefix: str = "") -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                try:
                    return await func(*args, **kwargs)
                except HTTPException:
                    raise
                except Exception as exc:
                    message = f"{detail_prefix}{exc}" if detail_prefix else str(exc)
                    raise HTTPException(status_code=500, detail=message) from exc

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return func(*args, **kwargs)
            except HTTPException:
                raise
            except Exception as exc:
                message = f"{detail_prefix}{exc}" if detail_prefix else str(exc)
                raise HTTPException(status_code=500, detail=message) from exc

        return sync_wrapper  # type: ignore[return-value]

    return decorator


def log_operation(logger: logging.Logger, operation: str) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                logger.info("%s start", operation)
                result = await func(*args, **kwargs)
                logger.info("%s done", operation)
                return result

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            logger.info("%s start", operation)
            result = func(*args, **kwargs)
            logger.info("%s done", operation)
            return result

        return sync_wrapper  # type: ignore[return-value]

    return decorator
