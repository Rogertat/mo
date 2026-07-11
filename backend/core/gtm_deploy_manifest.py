"""Compat shim — canonical module is ``core.platform.gtm.manifest``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.gtm.manifest")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
