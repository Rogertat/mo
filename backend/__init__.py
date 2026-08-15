"""Package marker for backend.

Docker copies this tree to WORKDIR ``/app``. pytest-cov then imports this file
as the ``app`` package and would otherwise shadow ``app.py``, so
``from app import AdobeAuthService`` fails. Resolve names from ``app.py`` on
demand when this directory is imported as a package.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import import_module
from typing import Any


@lru_cache(maxsize=1)
def _app_module():
    return import_module(f"{__name__}.app")


def __getattr__(name: str) -> Any:
    try:
        return getattr(_app_module(), name)
    except AttributeError as exc:
        raise AttributeError(
            f"module {__name__!r} has no attribute {name!r}"
        ) from exc
