"""Typed errors for graceful CLI handling."""

from __future__ import annotations


class GtmTagScanError(Exception):
    """Base error for the GTM Tag Scan POC."""

    def __init__(self, message: str, *, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class InvalidInputError(GtmTagScanError):
    """URL / path could not be interpreted."""


class ResourceInaccessibleError(GtmTagScanError):
    """Remote resource could not be fetched."""


class ContainerNotFoundError(GtmTagScanError):
    """No GTM gtm.js container discovered."""


class NotGtmContainerError(GtmTagScanError):
    """Fetched content does not look like a GTM runtime build."""


class AuthRequiredError(GtmTagScanError):
    """Resource appears to require authentication."""
