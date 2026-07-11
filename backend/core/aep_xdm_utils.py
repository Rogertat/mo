"""Compat shim — canonical module is ``core.platform.aep_websdk.xdm_utils``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.aep_websdk.xdm_utils")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
