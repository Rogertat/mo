"""Compat shim — canonical module is ``core.audit.interaction_filter_service``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.interaction_filter_service")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
