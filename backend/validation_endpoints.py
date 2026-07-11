"""Compat shim — canonical module is ``controllers.validation_controller``."""
from controllers.validation_controller import *  # noqa: F401,F403
from controllers import validation_controller as _controller

globals().update(
    {k: v for k, v in vars(_controller).items() if not k.startswith("__")}
)
