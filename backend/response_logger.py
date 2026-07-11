"""Compat shim — ResponseLogger / ResponseMiddleware live in ``middleware.decorators``."""
from middleware.decorators import ResponseLogger, ResponseMiddleware  # noqa: F401

__all__ = ["ResponseLogger", "ResponseMiddleware"]
