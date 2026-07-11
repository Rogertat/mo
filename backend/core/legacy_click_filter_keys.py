"""Compat shim — canonical module is ``core.interaction.legacy_click_filter_keys``."""
import importlib as _importlib

_mod = _importlib.import_module("core.interaction.legacy_click_filter_keys")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
