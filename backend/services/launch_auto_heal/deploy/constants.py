"""Launch library publish constants for heal deploy."""

LAUNCH_LIBRARY_BUILD_POLL_INTERVAL_SEC = 3.0
LAUNCH_LIBRARY_BUILD_MAX_WAIT_SEC = 300.0
LAUNCH_LIBRARY_RESOURCE_TYPES = ("rules", "data_elements", "extensions")
LAUNCH_LIBRARY_ADD_ORDER = ("extensions", "data_elements", "rules")

__all__ = [
    "LAUNCH_LIBRARY_ADD_ORDER",
    "LAUNCH_LIBRARY_BUILD_MAX_WAIT_SEC",
    "LAUNCH_LIBRARY_BUILD_POLL_INTERVAL_SEC",
    "LAUNCH_LIBRARY_RESOURCE_TYPES",
]
