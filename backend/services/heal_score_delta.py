"""Score-delta calculator — Dynamic Fix Guide §SCORE-DELTA / Plan §12.4.

The score adjusts by ``severity_weight(gap_code)`` for every row that
``RuntimeProofRunner`` classified as ``PASS``. Rows that flipped to FAIL
or LOW_CONFIDENCE *after* the heal (i.e. regressions caused by the
deploy) subtract ``1.5 × severity_weight(gap_code)``.

Public API:
  * ``compute_score_delta(healed, regressions, gap_codes) -> ScoreDelta``
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List

from services.launch_auto_heal.core.gap_resolver import (
    GapCode,
    REGRESSION_PENALTY_MULTIPLIER,
    severity_weight,
)
from services.tracking_contract_comparator import (
    GAP_DUPLICATE_TRACKING,
    GAP_MISSING_DATALAYER,
    GAP_MISSING_FIELD,
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    GAP_UNCLASSIFIED_ELEMENT,
    GAP_WRONG_BEACON_TYPE,
    GAP_WRONG_EVENT,
)


# Map comparator constants to our enum so callers can pass either.
def _coerce(code: object) -> GapCode:
    if isinstance(code, GapCode):
        return code
    if isinstance(code, str):
        return GapCode(code)
    raise TypeError(f"Unsupported gap_code type: {type(code).__name__}")


@dataclass
class ScoreDelta:
    """Detailed score breakdown returned to UI / heal records."""

    gains: List[Dict[str, Any]] = field(default_factory=list)
    regressions: List[Dict[str, Any]] = field(default_factory=list)
    total: int = 0

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "gains": self.gains,
            "regressions": self.regressions,
        }


def compute_score_delta(
    *,
    healed_rows: Iterable[dict],
    regressed_rows: Iterable[dict],
) -> ScoreDelta:
    """Compute ``ScoreDelta`` from per-row heal outcomes.

    ``healed_rows`` and ``regressed_rows`` are dicts with at least:
      * ``row_key``
      * ``gap_code`` — string or ``GapCode``
      * ``interaction_filter_key``
    """
    delta = ScoreDelta()

    for row in healed_rows:
        gap = _coerce(row.get("gap_code"))
        weight = severity_weight(gap)
        if weight <= 0:
            continue
        delta.gains.append(
            {
                "row_key": row.get("row_key"),
                "interaction_filter_key": row.get("interaction_filter_key"),
                "gap_code": gap.value,
                "weight": weight,
            }
        )
        delta.total += weight

    for row in regressed_rows:
        gap = _coerce(row.get("gap_code"))
        weight = severity_weight(gap)
        if weight <= 0:
            continue
        penalty = int(round(weight * REGRESSION_PENALTY_MULTIPLIER))
        delta.regressions.append(
            {
                "row_key": row.get("row_key"),
                "interaction_filter_key": row.get("interaction_filter_key"),
                "gap_code": gap.value,
                "weight": penalty,
            }
        )
        delta.total -= penalty

    return delta


# Public re-exports for tests / UI consumers.
__all__ = [
    "ScoreDelta",
    "compute_score_delta",
    "GAP_MISSING_TRACKING",
    "GAP_MISSING_DATALAYER",
    "GAP_WRONG_EVENT",
    "GAP_WRONG_BEACON_TYPE",
    "GAP_MISSING_FIELD",
    "GAP_DUPLICATE_TRACKING",
    "GAP_UNCLASSIFIED_ELEMENT",
    "GAP_NO_BLUEPRINT",
]
