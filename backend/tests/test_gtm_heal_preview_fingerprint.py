"""Phase 6.3 — GTM heal preview fingerprint drift."""

from __future__ import annotations

import pytest

from core.heal.gtm.preview import (
    assert_gtm_preview_fingerprint,
    build_gtm_heal_preview,
    plan_fingerprint,
)


def test_gtm_heal_preview_fingerprint_stable():
    ctx = {
        "scenario_ids": ["cta_1"],
        "row_keys": ["row-a"],
        "issue_types": ["missing"],
        "categories": ["Click"],
        "heal_rows": [
            {
                "scenario_id": "cta_1",
                "row_key": "row-a",
                "expected_contract": {"datalayer_event_name": "select_content"},
            }
        ],
    }
    a = build_gtm_heal_preview(ctx)
    b = build_gtm_heal_preview(ctx)
    assert a["preview_fingerprint"]
    assert a["preview_fingerprint"] == b["preview_fingerprint"]
    assert a["preview_fingerprint"] == plan_fingerprint(a["plan"])


def test_gtm_heal_preview_fingerprint_drift_409_shape():
    ctx = {
        "scenario_ids": ["cta_1"],
        "row_keys": ["row-a"],
        "heal_rows": [
            {
                "scenario_id": "cta_1",
                "row_key": "row-a",
                "event_name": "select_content",
            }
        ],
    }
    preview = build_gtm_heal_preview(ctx)
    fp = preview["preview_fingerprint"]
    ok = assert_gtm_preview_fingerprint(ctx, fp)
    assert ok.get("preview_fingerprint") == fp

    drifted = dict(ctx)
    drifted["scenario_ids"] = ["cta_1", "other"]
    with pytest.raises(ValueError, match="gtm_heal_plan_drift"):
        assert_gtm_preview_fingerprint(drifted, fp)
