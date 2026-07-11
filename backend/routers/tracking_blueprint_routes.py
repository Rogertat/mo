"""Compat shim — canonical module is ``controllers.tracking_blueprint_controller``."""
from controllers.tracking_blueprint_controller import *  # noqa: F401,F403
from controllers import tracking_blueprint_controller as _controller

# Re-export private helpers (tests/callers may patch routers.*._*)
globals().update(
    {k: v for k, v in vars(_controller).items() if not k.startswith("__")}
)

__all__ = [k for k in globals() if not k.startswith("_") or k == "router"]
