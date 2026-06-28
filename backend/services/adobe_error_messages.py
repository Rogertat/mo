"""Plain-language mapping for Adobe / HTTP errors (WBS 1.3).

Turns a raw Adobe API / HTTP error (status code + detail text) into a user-facing
**message** plus a concrete **next action**. The same mapping covers Reactor (Tags)
errors that work today and AEP Platform errors when live — notably the verified
403 "Api Key is invalid" entitlement gap. Pure and table-driven so it is fully
unit-tested and can be reused by the deploy step UI and the preflight banner (1.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class FriendlyError:
    """A user-facing error: short stable ``code`` + plain ``message`` + ``next_action``."""

    code: str
    message: str
    next_action: str

    def to_dict(self) -> Dict[str, str]:
        return {"code": self.code, "message": self.message, "next_action": self.next_action}


def humanize_adobe_error(
    status_code: Optional[int],
    detail: Optional[str] = None,
    *,
    context: str = "",
) -> FriendlyError:
    """Map an Adobe/HTTP error to a friendly message + next action.

    Args:
        status_code: HTTP status (or ``None`` for a non-HTTP failure, e.g. a network error).
        detail: Raw error body / message from Adobe (matched case-insensitively).
        context: Optional short label of what was being attempted (woven into messages).
    """
    text = str(detail or "")
    low = text.lower()
    sc = status_code
    where = f" while {context}" if context else ""

    # --- AEP Platform not entitled (the verified live state) ----------------- #
    if "api key is invalid" in low or "403003" in low:
        return FriendlyError(
            code="aep_not_entitled",
            message=(
                "Your Adobe key isn't authorized for Adobe Experience Platform, so the "
                "cloud setup steps can't run for real yet (they're simulated)."
            ),
            next_action=(
                "Ask your Adobe System Admin to add the 'Adobe Experience Platform API' to "
                "this key's Developer Console project and grant its product profile access "
                "to the sandbox."
            ),
        )

    # --- Tags/Launch not authorized ----------------------------------------- #
    if "no-available-orgs" in low or "not authorized for launch" in low or "launch access is not authorized" in low:
        return FriendlyError(
            code="launch_not_authorized",
            message="This Adobe account isn't authorized for Adobe Launch (Tags) on your organization.",
            next_action=(
                "In Adobe Developer Console, add the Adobe Launch API to the OAuth "
                "Server-to-Server credential and assign a product profile with Launch access, "
                "then save the configuration with the matching Organization ID."
            ),
        )

    # --- Sandbox-specific access (Platform entitled, sandbox not) ------------ #
    if "sandbox" in low and sc in (400, 403, 404):
        return FriendlyError(
            code="sandbox_no_access",
            message="The Adobe Experience Platform sandbox couldn't be reached with this key.",
            next_action=(
                "Confirm the sandbox name in Deploy settings and ensure the key's product "
                "profile has access to that sandbox."
            ),
        )

    # --- Auth / token ------------------------------------------------------- #
    if sc == 401 or "authentication failed" in low or "access_token" in low or ("token" in low and "expired" in low):
        return FriendlyError(
            code="auth_failed",
            message="Adobe sign-in failed or the session expired.",
            next_action="Re-check the Client ID, Client Secret and Organization ID in Deploy settings, then try again.",
        )

    # --- Rate limit --------------------------------------------------------- #
    if sc == 429 or "rate limit" in low or "too many requests" in low:
        return FriendlyError(
            code="rate_limited",
            message="Adobe is temporarily rate-limiting requests.",
            next_action="Wait a moment and retry; the deploy retries automatically on rate limits.",
        )

    # --- Idempotent "already exists" ---------------------------------------- #
    if sc in (400, 409) and ("title not unique" in low or "must be unique" in low or "already exists" in low):
        return FriendlyError(
            code="already_exists",
            message="This resource already exists in Adobe and was reused instead of recreated.",
            next_action="No action needed — the existing resource was linked automatically.",
        )

    # --- Not found ---------------------------------------------------------- #
    if sc == 404:
        return FriendlyError(
            code="not_found",
            message=f"Adobe couldn't find the requested resource{where}.",
            next_action="Verify the selected property/sandbox and IDs in Deploy settings, then retry.",
        )

    # --- Server-side -------------------------------------------------------- #
    if sc is not None and 500 <= sc < 600:
        return FriendlyError(
            code="adobe_server_error",
            message="Adobe returned a temporary server error.",
            next_action="Wait a minute and try again; if it persists, check the Adobe status page.",
        )

    # --- Generic client error ----------------------------------------------- #
    if sc is not None and 400 <= sc < 500:
        return FriendlyError(
            code="bad_request",
            message=f"Adobe rejected the request{where}.",
            next_action="Review the details below and the Deploy settings, then try again.",
        )

    # --- No status (network / unknown) -------------------------------------- #
    return FriendlyError(
        code="unknown",
        message=f"Couldn't reach Adobe{where}." if sc is None else f"Something went wrong with Adobe{where}.",
        next_action="Check your network/VPN and try again; if it persists, contact support.",
    )


def humanize_adobe_error_dict(
    status_code: Optional[int],
    detail: Optional[str] = None,
    *,
    context: str = "",
) -> Dict[str, Any]:
    """JSON-serialisable convenience wrapper around :func:`humanize_adobe_error`."""
    return humanize_adobe_error(status_code, detail, context=context).to_dict()
