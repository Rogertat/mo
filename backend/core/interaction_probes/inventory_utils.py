"""Compat shim — canonical module is ``core.interaction.probes.inventory_utils``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes.inventory_utils")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
