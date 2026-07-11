"""Compat shim — canonical module is ``core.audit.interaction_filter_defaults``."""
from __future__ import annotations

import importlib

_m = importlib.import_module("core.audit.interaction_filter_defaults")
globals().update({k: v for k, v in vars(_m).items() if not k.startswith("__")})
globals()["__all__"] = getattr(
    _m, "__all__", [k for k in vars(_m) if not k.startswith("_")]
)
