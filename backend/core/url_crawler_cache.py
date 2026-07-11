"""Compat shim — canonical module is ``core.audit.crawler_cache``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.crawler_cache")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
