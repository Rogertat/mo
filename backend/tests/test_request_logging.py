"""Tests for API request logging middleware and config."""

import logging

from monitoring.logging_config import _configure_api_access_logging
from middleware.request_logging import _should_log_path


def test_should_log_api_paths_only():
    assert _should_log_path("/api/projects/385") is True
    assert _should_log_path("/docs") is False
    assert _should_log_path("/api/health") is True


def test_api_access_logger_always_has_console_handler():
    _configure_api_access_logging()
    api_logger = logging.getLogger("api.access")
    assert api_logger.handlers
    assert api_logger.level == logging.INFO
