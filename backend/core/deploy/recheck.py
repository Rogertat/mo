"""Post-deploy re-check verdict logic (WBS 3.3) — pure, DB-free.

The re-check runs the EXISTING credential-free analytics scanner
(``services.quick_scan.runner.run_quick_scan_in_thread``) against the deployed
URL; this module turns that scan's result dict into a pass/fail verdict. Kept
pure so it's unit-testable without a browser, a DB, or HTTP.

The scan result exposes top-level detection booleans (see
``services/quick_scan/detection.py``): ``websdk_detected``,
``launch_container_detected``, ``gtm_detected``, ``ga_detected``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# Re-check lifecycle statuses (separate from the deploy-request state machine).
PENDING = "pending"
RUNNING = "running"
PASSED = "passed"
FAILED = "failed"
ERROR = "error"

# deployment_type -> the result keys that satisfy "the deploy is live on the page".
# For Adobe, either the Web SDK (alloy) or a Launch container counts as present.
EXPECTED_SIGNALS: Dict[str, List[str]] = {
    "adobe": ["websdk_detected", "launch_container_detected"],
    "gtm": ["gtm_detected"],
}

# All detection flags we snapshot onto the re-check row for transparency.
DETECTION_KEYS = (
    "websdk_detected",
    "launch_container_detected",
    "gtm_detected",
    "ga_detected",
)


def normalize_deployment_type(deployment_type: Optional[str]) -> str:
    return str(deployment_type or "").strip().lower()


def extract_detection_flags(scan_results: Optional[Dict[str, Any]]) -> Dict[str, bool]:
    """Pull the boolean detection flags out of a scan result dict (tolerant)."""
    results = scan_results or {}
    return {key: bool(results.get(key)) for key in DETECTION_KEYS}


@dataclass
class RecheckVerdict:
    status: str  # PASSED | FAILED | ERROR
    expected_signal: Optional[str]  # "adobe" | "gtm" | None
    detected: Dict[str, bool] = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "expected_signal": self.expected_signal,
            "detected": self.detected,
            "summary": self.summary,
        }


def evaluate_recheck(
    deployment_type: Optional[str],
    scan_results: Optional[Dict[str, Any]],
    *,
    scan_error: Optional[str] = None,
) -> RecheckVerdict:
    """Map a scan result to a re-check verdict.

    - ``scan_error`` set (the scan raised) -> ERROR.
    - deployment_type "adobe" -> PASSED if websdk OR launch container detected.
    - deployment_type "gtm"   -> PASSED if gtm detected.
    - unknown deployment_type -> ERROR (cannot decide what to look for).
    """
    dtype = normalize_deployment_type(deployment_type)
    flags = extract_detection_flags(scan_results)

    if scan_error:
        return RecheckVerdict(
            status=ERROR,
            expected_signal=dtype or None,
            detected=flags,
            summary=f"Re-check could not run: {scan_error}",
        )

    expected_keys = EXPECTED_SIGNALS.get(dtype)
    if not expected_keys:
        return RecheckVerdict(
            status=ERROR,
            expected_signal=dtype or None,
            detected=flags,
            summary=f"Unknown deployment type '{deployment_type}'; nothing to validate.",
        )

    matched = [key for key in expected_keys if flags.get(key)]
    if matched:
        return RecheckVerdict(
            status=PASSED,
            expected_signal=dtype,
            detected=flags,
            summary=f"{dtype} tagging detected on the page ({', '.join(matched)}).",
        )

    return RecheckVerdict(
        status=FAILED,
        expected_signal=dtype,
        detected=flags,
        summary=(
            f"{dtype} tagging NOT detected on the page "
            f"(checked {', '.join(expected_keys)})."
        ),
    )
