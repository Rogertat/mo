"""Compat shim package — prefer ``core.interaction.probes``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.probes")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
