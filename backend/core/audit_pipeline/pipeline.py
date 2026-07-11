"""Compat shim — canonical module is ``core.audit.pipeline.pipeline``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.pipeline.pipeline")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
