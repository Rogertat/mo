"""Compat shim — canonical module is ``core.heal.score_delta``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.score_delta")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
