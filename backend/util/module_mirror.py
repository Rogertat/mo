"""Re-export helpers for compatibility shims."""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Dict


def mirror_module(target_globals: Dict[str, object], module: str | ModuleType) -> None:
    """Copy public and private module members into target_globals."""
    resolved = importlib.import_module(module) if isinstance(module, str) else module
    for name in dir(resolved):
        if name.startswith("__"):
            continue
        target_globals[name] = getattr(resolved, name)
