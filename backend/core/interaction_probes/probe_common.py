"""Compat shim — canonical module is ``core.interaction.probes.probe_common``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes.probe_common")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
