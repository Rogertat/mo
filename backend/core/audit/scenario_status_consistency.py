"""Detect when audit scenario PASS/WARN status contradicts details or evidence."""

from __future__ import annotations

import re
from typing import Any, Iterable, Optional, Sequence

_PASS_CONTRADICTION_RULES: dict[str, tuple[re.Pattern[str], ...]] = {
    "adobe_analytics_beacons": (
        re.compile(r"no adobe analytics beacons found", re.I),
        re.compile(r"found 0 adobe analytics beacons", re.I),
    ),
    "rsid_detection": (
        re.compile(r"no rsid found", re.I),
    ),
    "pagename_detection": (
        re.compile(r"no pagename found", re.I),
    ),
}


def _text_blob(details: Any, evidence: Any) -> str:
    parts: list[str] = []
    if details is not None:
        parts.append(str(details))
    if isinstance(evidence, Sequence) and not isinstance(evidence, (str, bytes)):
        for item in evidence:
            parts.append(str(item))
    elif evidence is not None:
        parts.append(str(evidence))
    return "\n".join(parts)


def pass_status_contradicts_details(
    scenario_id: str,
    status: str,
    *,
    details: Any = None,
    evidence: Any = None,
) -> bool:
    """Return True when a PASS/WARN row still reads like a failure."""
    normalized_status = str(status or "").strip().upper()
    if normalized_status not in {"PASS", "WARN"}:
        return False

    sid = str(scenario_id or "").strip().lower()
    patterns = _PASS_CONTRADICTION_RULES.get(sid)
    if not patterns:
        return False

    blob = _text_blob(details, evidence)
    if not blob.strip():
        return False

    return any(pattern.search(blob) for pattern in patterns)


def effective_scenario_status(
    scenario_id: str,
    status: str,
    *,
    details: Any = None,
    evidence: Any = None,
) -> str:
    """Downgrade contradictory PASS/WARN rows to FAIL for scoring and heal patches."""
    current = str(status or "").strip().upper() or "UNKNOWN"
    if pass_status_contradicts_details(
        scenario_id,
        current,
        details=details,
        evidence=evidence,
    ):
        return "FAIL"
    return current
