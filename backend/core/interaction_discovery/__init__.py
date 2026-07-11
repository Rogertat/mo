"""Compat shim package — prefer ``core.interaction.discovery``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.discovery")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
