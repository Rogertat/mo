"""Logging setup package — exception handling lives in ``middleware/``."""
from monitoring.structured_logging import log_error, log_info, log_warning

__all__ = [
    "log_error",
    "log_info",
    "log_warning",
]
