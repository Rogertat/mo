"""Step 2: the AEP engine emits the same category_breakdown + score_interpretation Adobe does,
so the dashboard's category/severity numbers + health label populate for AEP (were missing)."""

import pytest

from core.audit.engines.aep import AepWebSdkAuditEngine, _beacon_urls_for_capture


def _engine():
    return AepWebSdkAuditEngine(None)


# --- Regression: qualcomm.com produced 0 scenarios / score 0 because the audit crashed the moment
# it captured a /ee request (AttributeError: 'str' object has no attribute 'get'), and first-party
# Edge domains were not recognized as active Web SDK. ---

def test_beacon_urls_for_capture_handles_string_items():
    # interact_ee_requests are plain URL strings; this used to crash and empty the whole audit.
    urls = [
        "https://analytics.qualcomm.com/ee/ind1/v1/interact?configId=abc",
        "https://adobedc.demdex.net/ee/v1/interact",
    ]
    assert _beacon_urls_for_capture(urls) == urls


def test_beacon_urls_for_capture_handles_dicts_and_empties():
    items = [{"url": "https://x/ee/v1/interact"}, "", None, "https://y/ee/v2/interact"]
    assert _beacon_urls_for_capture(items) == ["https://x/ee/v1/interact", "https://y/ee/v2/interact"]


def _websdk_detection(websdk_ee=True):
    """A detection dict for a site with a real, active first-party Web SDK (qualcomm-like)."""
    return {
        "websdk_detected_via_ee": websdk_ee,
        "ee_interact_calls": 14,
        "ee_event_records": [{"eventType": "web.webpagedetails.pageviews"}],
        "ee_event_issues": [],
        "ee_classification_counts": {},
        "alloy_object_present": True,
        "launch_scripts": ["https://assets.adobedtm.com/launch-abc.min.js"],
        "js_check": {"hasSatellite": True},
        "has_interact_ee": True,
        "interact_ee_requests": ["https://analytics.qualcomm.com/ee/ind1/v1/interact?configId=abc"],
        "config_id": "9a682f1c",
        "has_valid_page_view": True,
        "page_view_evidence": ["eventType=web.webpagedetails.pageViews"],
        "xdm_payloads": [],
    }


def test_scenario_results_nonempty_for_real_websdk_site():
    # The "0 scenarios" symptom: a site with real Web SDK must emit the always-on infra rows.
    scenarios = _engine()._generate_aep_scenario_results(_websdk_detection(), None, None, None)
    ids = {s["scenario_id"] for s in scenarios}
    assert {"aep_alloy_launch", "aep_config_id", "aep_page_view"} <= ids
    assert "aep_interact_ee" not in ids
    assert "aep_ee_interact_active" not in ids
    assert "aep_ee_events_present" not in ids


def test_ee_noise_rows_not_emitted_for_page_load_baseline():
    # Page Load UI keeps alloy + page view + config id only.
    ids = {s["scenario_id"] for s in _engine()._generate_aep_scenario_results(_websdk_detection(True), None, None, None)}
    assert "aep_ee_interact_active" not in ids
    assert "aep_ee_events_present" not in ids
    assert "aep_interact_ee" not in ids
    assert {"aep_alloy_launch", "aep_config_id", "aep_page_view"} <= ids


def test_ee_scenarios_skipped_without_ee_but_infra_still_present():
    scenarios = _engine()._generate_aep_scenario_results(_websdk_detection(False), None, None, None)
    ids = {s["scenario_id"] for s in scenarios}
    assert "aep_ee_interact_active" not in ids
    assert "aep_alloy_launch" in ids  # infra rows still present (never empty)


def test_weighted_score_emits_full_category_breakdown_shape():
    # Mirrors the Adobe engine's category_scores entry shape (was thin {score, weight} before).
    scenarios = [
        {"scenario_id": "aep_alloy_launch", "scenario_title": "Alloy", "status": "PASS"},
        {"scenario_id": "aep_click_tracking_classified", "scenario_title": "Clicks", "status": "FAIL"},
        {"scenario_id": "aep_form_submit_classified", "scenario_title": "Form", "status": "WARN"},
    ]
    result = _engine()._calculate_aep_weighted_score(scenarios)
    assert "health_score" in result
    cats = result["category_scores"]
    assert cats, "expected at least one category"
    entry = next(iter(cats.values()))
    # The fields the dashboard's category_breakdown needs:
    for key in ("score", "score_percentage", "total", "passed", "warned", "failed", "orphaned", "info", "weight"):
        assert key in entry, f"missing {key}"


def test_weighted_score_counts_statuses_per_category():
    scenarios = [
        {"scenario_id": "aep_click_tracking_classified", "scenario_title": "Clicks", "status": "FAIL"},
        {"scenario_id": "aep_button_click_tracking", "scenario_title": "Buttons", "status": "WARN"},
    ]
    cats = _engine()._calculate_aep_weighted_score(scenarios)["category_scores"]
    # Both map to the AEP "Interaction" scoring category.
    interaction = cats["Interaction"]
    assert interaction["total"] == 2
    assert interaction["failed"] == 1
    assert interaction["warned"] == 1
    assert interaction["passed"] == 0


@pytest.mark.parametrize(
    "score,label,status",
    [
        (95, "Excellent", "EXCELLENT"),
        (80, "Good", "GOOD"),
        (65, "Fair", "FAIR"),
        (50, "Poor", "POOR"),
        (20, "Critical", "CRITICAL"),
    ],
)
def test_score_interpretation_bands_match_adobe(score, label, status):
    interp = AepWebSdkAuditEngine._aep_score_interpretation(score)
    assert interp["label"] == label
    assert interp["status"] == status
    assert interp["score"] == score
    assert interp["description"]


# --- INFO neutrality (2026-06-30 fix) ---------------------------------------------------------
# An INFO row means "not applicable to this site" (no search box, not e-commerce, no form fired
# during the audit). It must be NEUTRAL: excluded from BOTH the numerator and the denominator of
# the category score, and an all-INFO category is dropped from the weighted average entirely.
# Previously INFO sat in the denominator (pts / len(scenarios)) and silently lowered the score.

def _S(sid, status):
    return {"scenario_id": sid, "scenario_title": "", "status": status}


def test_info_row_is_neutral_excluded_from_denominator():
    engine = _engine()
    with_info = [_S("aep_click_tracking_classified", "PASS"), _S("aep_commerce_events_classified", "INFO")]
    without_info = [_S("aep_click_tracking_classified", "PASS")]
    res_with = engine._calculate_aep_weighted_score(with_info)
    res_without = engine._calculate_aep_weighted_score(without_info)
    # INFO is neutral -> the health score is identical with or without the INFO row.
    assert res_with["health_score"] == res_without["health_score"] == 100
    interaction = res_with["category_scores"]["Interaction"]
    assert interaction["score"] == 1.0       # PASS only; the INFO row is NOT in the denominator
    assert interaction["total"] == 2         # ...but display still shows both rows
    assert interaction["info"] == 1
    assert interaction["scored"] == 1
    assert interaction["counts_toward_score"] is True


def test_all_info_category_excluded_from_health_score():
    engine = _engine()
    scenarios = [_S("aep_click_tracking_classified", "PASS"), _S("aep_form_submit_classified", "INFO")]
    res = engine._calculate_aep_weighted_score(scenarios)
    # The Form category is entirely INFO -> neutral -> excluded from the weighted average, so it
    # cannot drag the score to 0 (the old behaviour gave Form score 0.0 and pulled health down).
    assert res["health_score"] == 100
    form = res["category_scores"]["Form"]
    assert form["counts_toward_score"] is False
    assert form["info"] == 1
    assert form["scored"] == 0


def test_info_neutral_cocacola_regression_vector_scores_80_not_61():
    """Real coca-cola.com scenario set: scored 61 (Fair) with INFO in the denominator; with INFO
    neutralised it scores 80 (Good) — its real tracking (clicks/page-view/config/tag-firing all
    PASS) is genuinely good and shouldn't be penalised for lacking search/forms/commerce."""
    engine = _engine()
    scenarios = [
        _S("aep_ee_interact_active", "PASS"), _S("aep_ee_events_present", "PASS"),
        _S("aep_alloy_launch", "WARN"), _S("aep_interact_ee", "PASS"), _S("aep_config_id", "PASS"),
        _S("aep_page_view", "PASS"), _S("aep_click_tracking_classified", "PASS"),
        _S("aep_internal_search_classified", "INFO"), _S("aep_form_submit_classified", "INFO"),
        _S("aep_commerce_events_classified", "INFO"), _S("aep_scroll_depth", "WARN"),
        _S("aep_duplicate_events", "PASS"), _S("aep_multiple_datastreams", "PASS"),
        _S("aep_excessive_firing", "PASS"),
        _S("hover_animation_tracking", "FAIL"), _S("hover_animation_tracking", "FAIL"),
        _S("hover_zoom_tracking", "FAIL"), _S("hover_zoom_tracking", "FAIL"),
        _S("aep_hover_tracking", "FAIL"), _S("aep_hover_tracking", "FAIL"), _S("aep_hover_tracking", "FAIL"),
        _S("dropdown_menu_tracking", "PASS"), _S("dropdown_menu_tracking", "PASS"),
        _S("image_click_tracking", "PASS"),
        _S("horizontal_scroll_tracking", "FAIL"), _S("infinite_scroll_tracking", "WARN"),
        _S("parallax_scroll_tracking", "FAIL"), _S("scroll_reveal_animation_tracking", "WARN"),
        _S("sticky_scroll_tracking", "PASS"),
    ]
    assert engine._calculate_aep_weighted_score(scenarios)["health_score"] == 80
