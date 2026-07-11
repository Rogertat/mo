"""Compat shim — canonical module is ``core.platform.aep_websdk.tags_client``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.aep_websdk.tags_client")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
