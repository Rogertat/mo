"""Compat shim — canonical module is ``core.platform.gtm.deploy_catalog``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.gtm.deploy_catalog")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
