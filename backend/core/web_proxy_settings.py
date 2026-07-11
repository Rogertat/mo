"""Compat shim — canonical module is ``core.browser.web_proxy_settings``."""
import importlib as _importlib

_mod = _importlib.import_module("core.browser.web_proxy_settings")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
