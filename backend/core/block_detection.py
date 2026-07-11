"""Compat shim — canonical module is ``core.interaction.block_detection``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.block_detection")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
