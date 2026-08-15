"""Validate that fetched content is a Google Tag Manager gtm.js runtime."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .errors import NotGtmContainerError


@dataclass
class ValidationResult:
    is_gtm: bool
    confidence: str  # high | medium | low
    signals: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_gtm_container(body: str, *, container_type_hint: str = "") -> ValidationResult:
    text = body or ""
    signals: List[str] = []
    warnings: List[str] = []

    has_gtm_js = "gtm.js" in text or "googletagmanager.com" in text
    has_resource = '"macros"' in text and '"tags"' in text and '"rules"' in text
    has_predicates = '"predicates"' in text
    has_google_tag = "google_tag_manager" in text or "__googtag" in text or "__gaawe" in text
    looks_js = ("function" in text) or ("var " in text) or ("const " in text)

    if has_resource:
        signals.append("GTM resource object (macros/tags/rules) present")
    if has_predicates:
        signals.append("predicates[] present")
    if has_google_tag:
        signals.append("GA4/GTM tag templates present")
    if has_gtm_js:
        signals.append("gtm.js / googletagmanager markers present")
    if container_type_hint == "gtm":
        signals.append("filename matches gtm.js")

    is_gtm = bool(has_resource and looks_js)
    if not is_gtm and container_type_hint == "gtm" and looks_js and has_google_tag:
        is_gtm = True
        warnings.append("Weak resource markers - filename matched with tag templates only")

    if not looks_js:
        warnings.append("Content does not look like JavaScript")
    if len(text) < 200:
        warnings.append("Container body is unusually small")
    if "<html" in text[:500].lower():
        warnings.append("Fetched body looks like HTML, not gtm.js")
        is_gtm = False

    if is_gtm and has_resource and has_predicates:
        confidence = "high"
    elif is_gtm:
        confidence = "medium"
    else:
        confidence = "low"

    result = ValidationResult(
        is_gtm=is_gtm,
        confidence=confidence,
        signals=signals,
        warnings=warnings,
    )

    if not result.is_gtm:
        raise NotGtmContainerError(
            "Fetched content does not appear to be a GTM gtm.js runtime.",
            hint=(
                "Expected gtm.js?id=GTM-XXXX with macros/tags/predicates/rules arrays. "
                "If the URL requires login, public Tag Scan cannot assess it."
            ),
        )

    return result
