"""Unit tests for ``services.heal_score_delta``.

Implements Dynamic Fix Guide §SCORE-DELTA:
  - positive weight per passing row equals severity_weight(gap)
  - regression penalty is 1.5 × severity_weight(gap)
"""

from __future__ import annotations

import pytest

from services.launch_auto_heal.core.gap_resolver import (
    GAP_DUPLICATE_TRACKING,
    GAP_MISSING_DATALAYER,
    GAP_MISSING_FIELD,
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    GAP_UNCLASSIFIED_ELEMENT,
    GAP_WRONG_BEACON_TYPE,
    GAP_WRONG_EVENT,
    REGRESSION_PENALTY_MULTIPLIER,
)
from services.heal_score_delta import compute_score_delta


def _row(row_key, gap):
    return {"row_key": row_key, "interaction_filter_key": "cta", "gap_code": gap}


def test_positive_score_per_passing_row():
    delta = compute_score_delta(
        healed_rows=[_row("r1", GAP_MISSING_TRACKING), _row("r2", GAP_MISSING_DATALAYER)],
        regressed_rows=[],
    )
    assert delta.total == 5 + 4
    assert len(delta.gains) == 2


def test_regression_subtracts_one_and_a_half_x_weight():
    delta = compute_score_delta(
        healed_rows=[_row("r1", GAP_MISSING_TRACKING)],
        regressed_rows=[_row("r1", GAP_MISSING_TRACKING)],
    )
    expected_penalty = int(round(5 * REGRESSION_PENALTY_MULTIPLIER))  # 8 with 1.5×5
    assert delta.total == 5 - expected_penalty


def test_zero_weight_codes_contribute_nothing():
    delta = compute_score_delta(
        healed_rows=[_row("r1", GAP_NO_BLUEPRINT), _row("r2", GAP_UNCLASSIFIED_ELEMENT)],
        regressed_rows=[],
    )
    assert delta.total == 0
    assert delta.gains == []


@pytest.mark.parametrize("code,weight", [
    (GAP_MISSING_TRACKING, 5),
    (GAP_MISSING_DATALAYER, 4),
    (GAP_WRONG_BEACON_TYPE, 3),
    (GAP_WRONG_EVENT, 3),
    (GAP_MISSING_FIELD, 2),
    (GAP_DUPLICATE_TRACKING, 2),
    (GAP_UNCLASSIFIED_ELEMENT, 0),
    (GAP_NO_BLUEPRINT, 0),
])
def test_severity_weight_round_trip(code, weight):
    delta = compute_score_delta(
        healed_rows=[_row("r1", code)],
        regressed_rows=[],
    )
    assert delta.total == weight
