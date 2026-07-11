"""Compat shim — canonical module is ``core.interaction.probes.beacon_capture``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes.beacon_capture")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
