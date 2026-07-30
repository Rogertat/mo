"""Conservative safety classifier for CDP interaction execution (Phase 5 / E5-S2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlparse
from typing import Any, Dict

POLICY_VERSION = "cdp-safety-v1"

_BLOCK_TEXT_TOKENS = (
    "logout",
    "log out",
    "sign out",
    "delete",
    "remove",
    "unsubscribe",
    "checkout",
    "place order",
    "purchase",
    "buy now",
    "payment",
    "pay now",
)

_BLOCK_HREF_PREFIXES = (
    "mailto:",
    "tel:",
    "javascript:",
)

_BLOCK_DOWNLOAD_SUFFIXES = (
    ".pdf",
    ".zip",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
)

_BLOCK_TEXT_EXACT = (
    "subscribe",
    "confirm",
    "save",
    "update account",
    "change password",
)


@dataclass(frozen=True)
class SafetyDecision:
    decision: str
    reason: str = ""
    policy_version: str = POLICY_VERSION
    signals: Dict[str, Any] = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.decision in {"allow", "allow_with_override"}

    def to_metadata(self) -> Dict[str, Any]:
        return {
            "safety_decision": self.decision,
            "safety_reason": self.reason,
            "safety_policy_version": self.policy_version,
            "safety_signals": dict(self.signals),
        }


def classify_cdp_interaction_safety(
    *,
    filter_key: str,
    action: str,
    control: Dict[str, Any],
    page_url: str = "",
    allow_risky_override: bool = False,
    override_reason: str = "",
) -> SafetyDecision:
    """Decide whether a discovered interaction is safe to execute automatically."""
    key = str(filter_key or "").strip().lower()
    action = str(action or "").strip().lower()
    text = " ".join(
        str(control.get(name) or "").strip().lower()
        for name in ("text", "aria_label", "heading")
    ).strip()
    href = str(control.get("href") or "").strip().lower()
    input_type = str(control.get("input_type") or "").strip().lower()
    signals: Dict[str, Any] = {
        "filter_key": key,
        "action": action,
        "href": href[:200],
        "input_type": input_type,
    }
    if allow_risky_override:
        signals["override_reason"] = str(override_reason or "").strip()

    if key in {"page_load", "scroll", "horizontal_scroll", "scroll_reveal_animation"}:
        return SafetyDecision("allow", signals=signals)

    if href.startswith(_BLOCK_HREF_PREFIXES):
        return SafetyDecision(
            "block",
            reason=f"blocked href scheme: {href.split(':', 1)[0]}",
            signals=signals,
        )

    if any(href.endswith(sfx) for sfx in _BLOCK_DOWNLOAD_SUFFIXES):
        return SafetyDecision(
            "block",
            reason="download/document link",
            signals=signals,
        )

    if page_url and href.startswith(("http://", "https://")):
        page_host = urlparse(page_url).netloc.lower()
        href_host = urlparse(href).netloc.lower()
        if page_host and href_host and page_host != href_host:
            return SafetyDecision(
                "block",
                reason="external navigation",
                signals=signals,
            )

    for token in _BLOCK_TEXT_TOKENS:
        if token in text or token in href:
            if allow_risky_override:
                return SafetyDecision(
                    "allow_with_override",
                    reason=override_reason or f"override approved for risky token: {token}",
                    signals=signals,
                )
            return SafetyDecision(
                "block",
                reason=f"risky text or href token: {token}",
                signals=signals,
            )

    for token in _BLOCK_TEXT_EXACT:
        if token in text:
            return SafetyDecision(
                "block",
                reason=f"risky confirmation token: {token}",
                signals=signals,
            )

    if input_type in {"password", "file"}:
        return SafetyDecision(
            "block",
            reason=f"unsafe input type: {input_type}",
            signals=signals,
        )

    if action == "submit" and not text and input_type not in {"search", "text"}:
        return SafetyDecision(
            "block",
            reason="unknown submit action",
            signals=signals,
        )

    return SafetyDecision("allow", signals=signals)
