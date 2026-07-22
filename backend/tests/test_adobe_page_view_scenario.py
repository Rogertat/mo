"""Single combined Adobe page-view scenario (beacon + RSID + PageName)."""

from core.audit.engines.launch import AdvancedAnalyticsAuditEngine

LEGACY_INFRA_IDS = {
    "adobe_analytics_beacons",
    "adobe_analytics_js",
    "adobe_launch",
    "adobe_dtm",
    "multiple_server_calls",
    "rsid_detection",
    "multiple_report_suite",
    "pagename_detection",
}


def _detection(**overrides):
    base = {
        "ss_beacon_urls": [],
        "rsids_found": [],
        "pagenames_found": [],
        "challenge_detected": False,
    }
    base.update(overrides)
    return base


def _scenarios(detection):
    engine = AdvancedAnalyticsAuditEngine()
    return engine._generate_scenario_results(detection)


def _page_view_row(detection):
    rows = {s["scenario_id"]: s for s in _scenarios(detection)}
    return rows["adobe_page_view"]


def test_page_view_passes_with_beacon_rsid_and_pagename():
    row = _page_view_row(
        _detection(
            ss_beacon_urls=["https://metrics.example.com/b/ss/rsid1/1?pageName=Home"],
            rsids_found=["rsid1"],
            pagenames_found=["Home"],
        )
    )
    assert row["status"] == "PASS"
    assert row["interaction_filter_key"] == "page_load"
    assert "rsid1" in row["details"]
    assert "Home" in row["details"]


def test_page_view_stamps_observed_contract_from_page_datalayer_pushes():
    engine = AdvancedAnalyticsAuditEngine()
    engine._audit_data_layer_pushes = [
        {"event": "gtm.js"},
        {
            "event": "pageView",
            "pageInfo": {
                "name": "About Us",
                "url": "https://example.com/about.html",
                "path": "/about.html",
            },
        },
    ]
    rows = {s["scenario_id"]: s for s in engine._generate_scenario_results(_detection())}
    row = rows["adobe_page_view"]
    observed = row.get("observed_contract") or {}
    pushes = observed.get("datalayer_pushes") or []
    assert any(
        isinstance(push, dict) and str(push.get("event") or "") == "pageView"
        for push in pushes
    )
    candidates = observed.get("datalayer_candidates") or []
    assert candidates
    assert isinstance(observed.get("capture_window"), dict)
    assert observed["capture_window"].get("after_count") == len(candidates)
    meta = row.get("element_metadata") or {}
    assert meta.get("observed_contract")


def test_page_view_fails_and_lists_missing_parts():
    row = _page_view_row(_detection())
    assert row["status"] == "FAIL"
    assert "page-view beacon (/b/ss/)" in row["details"]
    assert "RSID" in row["details"]
    assert "PageName" in row["details"]


def test_page_view_fails_when_only_pagename_missing():
    row = _page_view_row(
        _detection(
            ss_beacon_urls=["https://metrics.example.com/b/ss/rsid1/1"],
            rsids_found=["rsid1"],
        )
    )
    assert row["status"] == "FAIL"
    assert "PageName" in row["details"]
    assert "RSID" not in row["details"].split("missing:")[1].replace("PageName", "")


def test_page_view_warns_on_challenge_without_beacon():
    row = _page_view_row(
        _detection(
            challenge_detected=True,
            challenge_reason="Cloudflare challenge detected.",
            challenge_signals=["cf-challenge"],
        )
    )
    assert row["status"] == "WARN"
    assert row["evidence"] == ["cf-challenge"]


def test_legacy_infrastructure_rows_are_not_emitted():
    ids = {s["scenario_id"] for s in _scenarios(_detection())}
    assert "adobe_page_view" in ids
    assert not (ids & LEGACY_INFRA_IDS)


def test_pagenames_are_deduplicated_in_details():
    row = _page_view_row(
        _detection(
            ss_beacon_urls=["https://metrics.example.com/b/ss/rsid1/1?pageName=Home"] * 2,
            rsids_found=["rsid1"],
            pagenames_found=["Home", " Home ", "Home"],
        )
    )
    assert row["status"] == "PASS"
    assert row["details"].count("Home") == 1
