"""Compat shim — canonical module is ``core.audit.pipeline.helpers``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.pipeline.helpers")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
