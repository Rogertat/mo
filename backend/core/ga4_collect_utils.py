"""Compat shim — canonical module is ``core.platform.gtm.ga4_collect_utils``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.gtm.ga4_collect_utils")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
