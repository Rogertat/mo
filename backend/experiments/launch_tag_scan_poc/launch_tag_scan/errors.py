"""Typed errors for graceful CLI handling."""

from __future__ import annotations


class LaunchTagScanError(Exception):
    """Base error for the Launch Tag Scan POC."""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class InvalidInputError(LaunchTagScanError):
    """URL / path could not be interpreted."""


class ResourceInaccessibleError(LaunchTagScanError):
    """Remote resource could not be fetched."""


class ContainerNotFoundError(LaunchTagScanError):
    """No Adobe Launch / DTM container discovered."""


class NotLaunchContainerError(LaunchTagScanError):
    """Fetched content does not look like an Adobe Launch build."""


class AuthRequiredError(LaunchTagScanError):
    """Resource appears to require authentication."""
