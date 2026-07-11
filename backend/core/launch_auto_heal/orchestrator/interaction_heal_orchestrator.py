"""Compat shim — canonical module is ``core.heal.launch.orchestrator.interaction_heal_orchestrator``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.launch.orchestrator.interaction_heal_orchestrator")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
