"""Compat shim — canonical module is ``core.interaction.probes.hover_subtype_probes``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes.hover_subtype_probes")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
