"""Package marker for backend.

Docker copies this tree to WORKDIR ``/app``. pytest-cov then imports this
directory as the ``app`` package, which would otherwise shadow ``app.py`` so
``from app import app`` yields the module (TypeError: not callable) and
``from app import AdobeAuthService`` fails.

Re-export public names from ``app.py``, including the FastAPI instance
``app``, so those imports resolve to the real application objects.
"""

from __future__ import annotations

import sys
from functools import lru_cache
from importlib import import_module
from pathlib import Path
from typing import Any

# pytest-cov --cov=. in Docker (WORKDIR /app) imports this directory as the
# ``app`` package, so app.py loads as ``app.app``. Its top-level imports
# (models, core, middleware, ...) need this directory on sys.path.
_BACKEND_ROOT = str(Path(__file__).resolve().parent)
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)


@lru_cache(maxsize=1)
def _app_module():
    return import_module(f"{__name__}.app")


def _export_app_py_public_names() -> None:
    mod = _app_module()
    for name in dir(mod):
        if name.startswith("_"):
            continue
        globals()[name] = getattr(mod, name)


_export_app_py_public_names()


def __getattr__(name: str) -> Any:
    try:
        return getattr(_app_module(), name)
    except AttributeError as exc:
        raise AttributeError(
            f"module {__name__!r} has no attribute {name!r}"
        ) from exc
