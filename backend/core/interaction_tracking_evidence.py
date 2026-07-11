"""Compat shim — canonical module is ``core.interaction.tracking_evidence``."""
from __future__ import annotations

import importlib

_m = importlib.import_module("core.interaction.tracking_evidence")
globals().update({k: v for k, v in vars(_m).items() if not k.startswith("__")})
globals()["__all__"] = getattr(
    _m, "__all__", [k for k in vars(_m) if not k.startswith("_")]
)
