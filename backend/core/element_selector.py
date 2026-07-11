"""Compat shim — canonical module is ``core.interaction.element_selector``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.element_selector")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
