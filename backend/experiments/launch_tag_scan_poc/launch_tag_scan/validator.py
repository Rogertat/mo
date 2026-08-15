"""Validate that fetched content is an Adobe Launch / DTM container."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .errors import NotLaunchContainerError


@dataclass
class ValidationResult:
    is_launch: bool
    is_dtm: bool
    confidence: str  # high | medium | low
    signals: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def validate_launch_container(body: str, *, container_type_hint: str = "") -> ValidationResult:
    text = body or ""
    signals: List[str] = []
    warnings: List[str] = []

    has_satellite = "_satellite" in text
    has_turbine = "turbine" in text.lower() or "buildInfo" in text
    has_launch_marker = "launch-" in text or "adobe" in text.lower()
    has_dtm = "satelliteLib" in text or "digitalData" in text[:5000]
    looks_js = ("function" in text) or ("=>" in text) or ("var " in text) or ("const " in text)

    if has_satellite:
        signals.append("_satellite present")
    if has_turbine:
        signals.append("turbine/buildInfo markers present")
    if "assets.adobedtm.com" in text:
        signals.append("adobedtm host reference present")
    if container_type_hint == "launch":
        signals.append("filename matches launch-*.min.js")
    if container_type_hint == "dtm":
        signals.append("filename matches satelliteLib-*.js")

    is_launch = bool(has_satellite or (container_type_hint == "launch" and looks_js and has_turbine))
    is_dtm = bool(container_type_hint == "dtm" or (has_dtm and not has_satellite and "satelliteLib" in text[:200]))

    if not looks_js:
        warnings.append("Content does not look like JavaScript")
    if len(text) < 200:
        warnings.append("Container body is unusually small")
    if "<html" in text[:500].lower():
        warnings.append("Fetched body looks like HTML, not a Launch library")
        is_launch = False

    if is_launch and has_satellite:
        confidence = "high"
    elif is_launch:
        confidence = "medium"
    elif container_type_hint == "launch" and looks_js:
        confidence = "low"
        warnings.append("Weak Launch signals - filename matched but runtime markers sparse")
        is_launch = True
    else:
        confidence = "low"

    result = ValidationResult(
        is_launch=is_launch,
        is_dtm=is_dtm and not is_launch,
        confidence=confidence,
        signals=signals,
        warnings=warnings,
    )

    if not result.is_launch and not result.is_dtm:
        raise NotLaunchContainerError(
            "Fetched content does not appear to be an Adobe Launch or DTM container.",
            hint=(
                "Expected launch-*.min.js / satelliteLib-*.js with _satellite or Turbine markers. "
                "If the URL requires login, public Tag Scan cannot assess it."
            ),
        )

    return result
