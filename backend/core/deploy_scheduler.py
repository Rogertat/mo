"""Compat shim — canonical module is ``core.governance.deploy_scheduler``."""
from core.governance.deploy_scheduler import *  # noqa: F401,F403
from core.governance import deploy_scheduler as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
