"""Compat shim — canonical module is ``core.audit.stage_timing``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.stage_timing")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
