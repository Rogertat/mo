"""Unit tests for website-menu audit URL segregation."""

from __future__ import annotations

from types import SimpleNamespace

from core.audit.website_menu_results import (
    build_website_menu_label_urls,
    build_website_menu_labels,
    build_website_menu_tree,
    classify_url_menu_path,
    humanize_menu_label,
    serialize_scenario_result,
)


def _sample_scenarios():
    return [
        SimpleNamespace(
            id=1,
            scenario_id="home_pass",
            scenario_title="Adobe Analytics Page View",
            source_url="https://xerago.ai/",
            status="PASS",
            interaction_filter_key="page_view",
            details="ok",
            recommendation="",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata=None,
        ),
        SimpleNamespace(
            id=2,
            scenario_id="home_fail",
            scenario_title="Adobe Analytics Signup",
            source_url="https://xerago.ai/",
            status="FAIL",
            interaction_filter_key="signup",
            details=None,
            recommendation="Step 1: Include this data layer snippet",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata={"control_label": "Signup"},
        ),
        SimpleNamespace(
            id=3,
            scenario_id="loan_warn",
            scenario_title="Adobe Analytics CTA",
            source_url="https://xerago.ai/loans/personal-loan",
            status="WARN",
            interaction_filter_key="cta",
            details="mismatch",
            recommendation="Fix mapping",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata=None,
        ),
        SimpleNamespace(
            id=4,
            scenario_id="loan_pass",
            scenario_title="Adobe Analytics Form",
            source_url="https://xerago.ai/loans/personal-loan/emi",
            status="PASS",
            interaction_filter_key="form",
            details=None,
            recommendation="",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata=None,
        ),
        SimpleNamespace(
            id=5,
            scenario_id="car_orphan",
            scenario_title="Adobe Analytics Orphan",
            source_url="https://xerago.ai/loans/car-loan",
            status="ORPHAN",
            interaction_filter_key=None,
            details=None,
            recommendation="",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata=None,
        ),
        SimpleNamespace(
            id=6,
            scenario_id="card_fail",
            scenario_title="Adobe Analytics Card",
            source_url="https://xerago.ai/credit-cards/rewards",
            status="FAIL",
            interaction_filter_key="card_click",
            details=None,
            recommendation="",
            evidence=[],
            category=None,
            ui_details=None,
            element_metadata=None,
        ),
    ]


def test_humanize_menu_label():
    assert humanize_menu_label("personal-loan") == "Personal Loan"
    assert humanize_menu_label("credit_cards") == "Credit Cards"
    assert humanize_menu_label("FAQ") == "FAQ"


def test_classify_home_and_loans():
    assert classify_url_menu_path("https://xerago.ai/") == ("home",)
    assert classify_url_menu_path("https://xerago.ai/index.html") == ("home",)
    assert classify_url_menu_path("https://xerago.ai/loans") == ("loans",)
    assert classify_url_menu_path("https://xerago.ai/loans/personal-loan") == (
        "loans",
        "personal-loan",
    )
    assert classify_url_menu_path(
        "https://xerago.ai/loans/personal-loan/apply"
    ) == ("loans", "personal-loan")
    assert classify_url_menu_path("https://xerago.ai/en/loans/car-loan") == (
        "loans",
        "car-loan",
    )


def test_build_website_menu_tree_groups_like_screenshot():
    tree = build_website_menu_tree(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        include_pages=True,
    )

    assert tree["audit_id"] == 99
    assert tree["home_host"] == "xerago.ai"
    assert tree["totals"]["urls"] == 5
    assert tree["totals"]["interactions"] == 6
    assert tree["totals"]["accurate"] == 2
    assert tree["totals"]["mistracked"] == 1
    assert tree["totals"]["dark_data"] == 2
    assert tree["totals"]["unutilized"] == 1

    by_key = {node["key"]: node for node in tree["menu"]}
    assert "home" in by_key
    assert by_key["home"]["label"] == "Home"
    assert by_key["home"]["subtitle"] == "xerago.ai"
    assert by_key["home"]["urls"] == 1
    assert by_key["home"]["pages"] == ["https://xerago.ai/"]
    assert by_key["home"]["children"] == []

    # Top-level menu: descending by url count (Loans 3 > Credit Cards/Home 1).
    assert [n["key"] for n in tree["menu"]] == ["loans", "credit-cards", "home"]

    loans = by_key["loans"]
    assert loans["label"] == "Loans"
    assert loans["urls"] == 3
    # Children also descending by urls (Personal Loan 2 > Car Loan 1).
    assert [c["key"] for c in loans["children"]] == [
        "loans/personal-loan",
        "loans/car-loan",
    ]
    child_keys = {c["key"]: c for c in loans["children"]}
    assert child_keys["loans/personal-loan"]["label"] == "Personal Loan"
    assert child_keys["loans/personal-loan"]["urls"] == 2
    assert child_keys["loans/car-loan"]["unutilized"] == 1

    cards = by_key["credit-cards"]
    assert cards["label"] == "Credit Cards"
    assert len(cards["children"]) == 1
    assert cards["children"][0]["label"] == "Rewards"


def test_labels_endpoint_returns_names_and_diagnostic_boxes():
    from datetime import datetime, timezone

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=7,
        overall_status="COMPLETED",
        created_date=datetime(2026, 8, 13, 3, 2, 47, tzinfo=timezone.utc),
        evidence_summary={"total_pages_scanned": 1},
        technical_details={},
    )
    result = build_website_menu_labels(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        audit=audit,
    )
    assert set(result.keys()) == {
        "audit_id",
        "audit_url",
        "home_host",
        "boxes",
        "totals",
        "labels",
        "interaction_scope_mode",
        "interaction_scope_tier_keys",
        "interaction_scope_by_tier",
    }
    assert result["interaction_scope_mode"] is None
    assert result["totals"]["key"] == "all"
    assert result["totals"]["label"] == "All"
    assert result["totals"]["urls"] == 5
    assert result["totals"]["interactions"] == 6
    assert result["totals"]["accurate"] == 2
    assert result["totals"]["mistracked"] == 1
    assert result["totals"]["dark_data"] == 2
    assert result["totals"]["unutilized"] == 1
    assert "pages" not in result["totals"]
    assert [n["key"] for n in result["labels"]] == ["loans", "credit-cards", "home"]
    loans = result["labels"][0]
    assert loans["key"] == "loans"
    assert loans["label"] == "Loans"
    assert loans["urls"] == 3
    assert loans["interactions"] == 3
    assert loans["accurate"] == 1
    assert loans["mistracked"] == 1
    assert loans["unutilized"] == 1
    assert "state_distribution" in loans
    assert "pages" not in loans
    assert [c["key"] for c in loans["children"]] == [
        "loans/personal-loan",
        "loans/car-loan",
    ]
    assert loans["children"][0]["urls"] == 2
    assert loans["children"][0]["label"] == "Personal Loan"
    assert "pages" not in loans["children"][0]
    home = result["labels"][2]
    assert home["key"] == "home"
    assert home["label"] == "Home"
    assert home["urls"] == 1
    assert home["accurate"] == 1
    assert home["dark_data"] == 1
    assert home["children"] == []
    for node in result["labels"]:
        assert "pages" not in node
        assert "page_results" not in node

    boxes = result["boxes"]
    assert boxes["diagnostic_score"] == 7
    assert boxes["diagnostic_score_out_of"] == 100
    assert boxes["overall_status"] == "COMPLETED"
    assert boxes["total_pages_scanned"] == 1
    assert boxes["diagnosis_on"] == "2026-08-13T03:02:47+00:00"
    assert boxes["diagnosis_duration_seconds"] is None
    # sample scenarios: PASS=2, WARN=1, FAIL=2, ORPHAN=1
    assert boxes["accurate"] == 2
    assert boxes["mistracked"] == 1
    assert boxes["dark_data"] == 2
    assert boxes["unutilized"] == 1
    assert boxes["overview"] == 6
    assert boxes["total_issues_found"] == 4  # WARN + FAIL + ORPHAN
    assert boxes["issues_by_tier"] == {"tier_1": 0, "tier_2": 0, "tier_3": 0}


def test_diagnostic_boxes_count_issues_by_tier():
    from core.audit.website_menu_results import build_diagnostic_boxes

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=7,
        overall_status="COMPLETED",
        created_date=None,
        evidence_summary={"total_pages_scanned": 1},
        technical_details={
            "interaction_scope_mode": "tier",
            "interaction_scope_tier_keys": ["tier_1", "tier_2", "tier_3"],
            "interaction_scope_by_tier": {
                "tier_1": ["page_view", "signup"],
                "tier_2": ["form", "cta"],
                "tier_3": ["card_click"],
            },
        },
        performance_metrics={},
    )
    boxes = build_diagnostic_boxes(audit=audit, scenarios=_sample_scenarios())
    assert boxes["total_issues_found"] == 4
    assert boxes["issues_by_tier"] == {"tier_1": 1, "tier_2": 1, "tier_3": 1}


def test_diagnostic_boxes_include_audit_duration():
    from datetime import datetime, timezone

    from core.audit.website_menu_results import build_diagnostic_boxes

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=22,
        overall_status="COMPLETED",
        created_date=datetime(2026, 8, 13, 8, 49, 5, tzinfo=timezone.utc),
        evidence_summary={"total_pages_scanned": 1, "scanning_time": "1m 12s"},
        technical_details={},
        performance_metrics={
            "audit": {"duration_seconds": 8},
            "diagnosis": {"duration_seconds": 64},
            "total": {"duration_seconds": 72},
        },
    )
    boxes = build_diagnostic_boxes(audit=audit, scenarios=_sample_scenarios())
    assert boxes["diagnosis_duration_seconds"] == 72


def test_diagnostic_boxes_duration_from_last_progress_without_metrics():
    from datetime import datetime, timezone

    from core.audit.website_menu_results import build_diagnostic_boxes

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=100,
        overall_status="COMPLETED",
        created_date=datetime(2026, 8, 14, 0, 19, 13, tzinfo=timezone.utc),
        last_progress_at=datetime(2026, 8, 14, 0, 19, 28, tzinfo=timezone.utc),
        evidence_summary={"total_pages_scanned": 1},
        technical_details={},
        performance_metrics=None,
    )
    boxes = build_diagnostic_boxes(audit=audit, scenarios=_sample_scenarios())
    assert boxes["diagnosis_duration_seconds"] == 15


def test_diagnostic_boxes_duration_from_celery_finish_timestamp():
    from datetime import datetime, timezone

    from core.audit.website_menu_results import build_diagnostic_boxes

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=100,
        overall_status="PASS",
        created_date=datetime(2026, 8, 14, 0, 18, 5, tzinfo=timezone.utc),
        last_progress_at=None,
        evidence_summary={},
        technical_details={
            "run_audit_finished_at": "2026-08-14T00:19:17+00:00",
            "audit_type": "gtm",
        },
        performance_metrics={},
    )
    boxes = build_diagnostic_boxes(audit=audit, scenarios=_sample_scenarios())
    assert boxes["diagnosis_duration_seconds"] == 72


def test_diagnostic_boxes_duration_from_scenario_created_date():
    from datetime import datetime, timezone

    from core.audit.website_menu_results import build_diagnostic_boxes

    start = datetime(2026, 8, 14, 0, 18, 0, tzinfo=timezone.utc)
    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=100,
        overall_status="COMPLETED",
        created_date=start,
        last_progress_at=None,
        evidence_summary={},
        technical_details={"audit_type": "aep_websdk"},
        performance_metrics=None,
    )
    scenarios = _sample_scenarios()
    scenarios[0].created_date = start
    scenarios[-1].created_date = datetime(2026, 8, 14, 0, 18, 41, tzinfo=timezone.utc)
    boxes = build_diagnostic_boxes(audit=audit, scenarios=scenarios)
    assert boxes["diagnosis_duration_seconds"] == 41


def test_resolve_audit_duration_prefers_run_audit_moves_over_inflated_evidence():
    from core.audit.website_menu_results import resolve_audit_duration_seconds

    audit = SimpleNamespace(
        created_date="2026-08-18T14:24:00+00:00",
        last_progress_at=None,
        evidence_summary={"duration_seconds": 296.111, "scanning_time": "4m 56s"},
        technical_details={
            "run_audit_started_at": "2026-08-18T14:26:28.526647+00:00",
            "run_audit_finished_at": "2026-08-18T14:28:56.111133+00:00",
            "run_audit_moves": [
                {"at": "2026-08-18T14:26:28.526647+00:00", "move": "page_visit_start"},
            ],
        },
        performance_metrics={},
    )
    duration = resolve_audit_duration_seconds(audit)
    assert duration is not None
    assert 147 <= duration <= 149


def test_label_urls_for_section_and_child():
    section = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="Loans",
    )
    assert section is not None
    assert section["key"] == "loans"
    assert section["urls"] == 3
    assert "https://xerago.ai/loans/personal-loan" in section["pages"]
    assert "https://xerago.ai/loans/car-loan" in section["pages"]
    assert len(section["children"]) == 2
    assert "page_results" in section
    assert len(section["page_results"]) == len(section["pages"])

    child = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="personal-loan",
    )
    assert child is not None
    assert child["key"] == "loans/personal-loan"
    assert child["parent_key"] == "loans"
    assert child["urls"] == 2
    assert set(child["pages"]) == {
        "https://xerago.ai/loans/personal-loan",
        "https://xerago.ai/loans/personal-loan/emi",
    }
    assert len(child["page_results"]) == 2
    by_url = {row["url"]: row for row in child["page_results"]}
    personal = by_url["https://xerago.ai/loans/personal-loan"]
    assert personal["scenario_count"] == 1
    assert personal["mistracked"] == 1
    row = personal["scenarios"][0]
    assert row["tracking_event"] == "Adobe Analytics CTA"
    assert row["issue_type"] == "Mistracked"
    assert row["interaction_type"] == "Cta"
    assert row["technical_fix"] == "Fix mapping"
    assert row["status"] == "WARN"

    home = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="home",
    )
    assert home is not None
    assert len(home["page_results"]) == 1
    home_page = home["page_results"][0]
    assert home_page["url"] == "https://xerago.ai/"
    assert home_page["scenario_count"] == 2
    assert home_page["dark_data"] == 1
    assert home_page["accurate"] == 1
    signup = next(
        s for s in home_page["scenarios"] if s["scenario_id"] == "home_fail"
    )
    assert signup["interaction_type"] == "Signup"
    assert signup["issue_type"] == "Dark Data"
    assert signup["metadata"] == "Signup"
    assert signup["technical_fix"].startswith("Step 1:")

    missing = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="does-not-exist",
    )
    assert missing is None


def test_serialize_preserves_and_falls_back_details():
    stored = serialize_scenario_result(
        SimpleNamespace(
            id=1,
            scenario_id="cdp_gtm_page_load",
            scenario_title="GTM Page Load",
            status="FAIL",
            details="No GTM/GA4 page view beacon observed after load.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://example.com/",
            interaction_filter_key="page_load",
            category=None,
            element_metadata=None,
        )
    )
    assert stored["details"] == "No GTM/GA4 page view beacon observed after load."
    assert stored["detail"] == stored["details"]

    fallback = serialize_scenario_result(
        SimpleNamespace(
            id=2,
            scenario_id="cdp_gtm_button_click_1",
            scenario_title="GTM Button Click",
            status="FAIL",
            details=None,
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://example.com/",
            interaction_filter_key="button_click",
            category=None,
            element_metadata={"control_label": "Customize"},
        )
    )
    assert fallback["details"] == "No GTM/GA4 beacon observed after 'Customize'."
    assert fallback["detail"] == fallback["details"]

    page_load = serialize_scenario_result(
        SimpleNamespace(
            id=3,
            scenario_id="cdp_adobe_page_load",
            scenario_title="Adobe Analytics Page Load",
            status="FAIL",
            details=None,
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://example.com/",
            interaction_filter_key="page_load",
            category=None,
            element_metadata=None,
        )
    )
    assert page_load["details"] == "No Adobe Analytics page view beacon observed after load."

    accurate = serialize_scenario_result(
        SimpleNamespace(
            id=4,
            scenario_id="cdp_adobe_click_phone",
            scenario_title="Adobe Analytics Click Phone",
            status="PASS",
            details=(
                "https://123.112.2o7.net/b/ss/123/1/JS-2.27.0-LGU4/"
                "s81287772045182?AQB=1&ndh=1&pf=1"
            ),
            ui_details=None,
            recommendation="",
            evidence=[
                "https://123.112.2o7.net/b/ss/123/1/JS-2.27.0-LGU4/s81287772045182?AQB=1"
            ],
            source_url="https://example.com/",
            interaction_filter_key="click_phone",
            category=None,
            element_metadata={"control_label": "Click Phone"},
        )
    )
    assert not str(accurate["details"]).startswith("http")
    assert accurate["details"] == "Adobe Analytics beacon observed after 'Click Phone'."

    adobe_stored_gtm = serialize_scenario_result(
        SimpleNamespace(
            id=5,
            scenario_id="page_load",
            scenario_title="Page Load",
            status="FAIL",
            details="No GTM/GA4 page view beacon observed after load.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://example.com/",
            interaction_filter_key="page_load",
            category=None,
            element_metadata={"platform": "launch"},
        )
    )
    assert adobe_stored_gtm["details"] == (
        "No Adobe Analytics page view beacon observed after load."
    )

    aep_stored_gtm = serialize_scenario_result(
        SimpleNamespace(
            id=6,
            scenario_id="button_click",
            scenario_title="Button Click",
            status="FAIL",
            details="No GTM/GA4 beacon observed after this interaction.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://example.com/",
            interaction_filter_key="button_click",
            category=None,
            element_metadata={"platform": "aep_websdk"},
        )
    )
    assert aep_stored_gtm["details"] == "No AEP beacon observed after this interaction."


def test_metadata_prefers_cta_text_over_page_url():
    row = serialize_scenario_result(
        SimpleNamespace(
            id=12,
            scenario_id="cdp_gtm_button_click_1",
            scenario_title="Button click",
            status="FAIL",
            details=None,
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://www.aurarcm.com/services/mid-and-back-end-functions",
            interaction_filter_key="button_click",
            category=None,
            element_metadata={
                "control_label": "Request a Demo",
                "page_url": "https://www.aurarcm.com/services/mid-and-back-end-functions",
            },
        )
    )
    assert row["metadata"] == "Request a Demo"

    page_load = serialize_scenario_result(
        SimpleNamespace(
            id=13,
            scenario_id="scenario_1",
            scenario_title="Page load",
            status="PASS",
            details="GTM/GA4 page view beacon observed.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://www.aurarcm.com/services/mid-and-back-end-functions",
            interaction_filter_key="page_load",
            category=None,
            element_metadata={
                "control_label": "Page load",
                "page_url": "https://www.aurarcm.com/services/mid-and-back-end-functions",
            },
        )
    )
    assert page_load["metadata"] == "Page load"


def test_interaction_type_uses_taxonomy_name_not_page_url():
    stored = serialize_scenario_result(
        SimpleNamespace(
            id=10,
            scenario_id="cdp_adobe_page_load",
            scenario_title="Adobe Analytics Page Load",
            status="FAIL",
            details="No Adobe Analytics page view beacon observed after load.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://xerago.ai/",
            interaction_filter_key="page_load",
            category=None,
            element_metadata={
                "control_label": "https://xerago.ai/",
                "label": "https://xerago.ai/",
            },
        )
    )
    assert stored["interaction_type"] == "Page Load"
    assert stored["interaction_filter_key"] == "page_load"
    assert stored["interaction_type"] != "https://xerago.ai/"


def test_interaction_type_infers_page_load_when_filter_key_missing():
    stored = serialize_scenario_result(
        SimpleNamespace(
            id=11,
            scenario_id="cdp_adobe_page_load",
            scenario_title="Adobe Analytics Page Load",
            status="FAIL",
            details="No Adobe Analytics page view beacon observed after load.",
            ui_details=None,
            recommendation="",
            evidence=[],
            source_url="https://xerago.ai/",
            interaction_filter_key=None,
            category=None,
            element_metadata={"control_label": "https://xerago.ai/"},
        )
    )
    assert stored["interaction_type"] == "Page Load"
    assert stored["interaction_filter_key"] == "page_load"


def test_website_menu_labels_include_tier_scope_snapshot():
    from datetime import datetime, timezone

    audit = SimpleNamespace(
        url="https://www.xerago.ai/",
        health_score=7,
        overall_status="COMPLETED",
        created_date=datetime(2026, 8, 13, 3, 2, 47, tzinfo=timezone.utc),
        evidence_summary={"total_pages_scanned": 1},
        technical_details={
            "interaction_scope_mode": "tier",
            "interaction_scope_tier_keys": ["tier_1"],
            "interaction_scope_by_tier": {"tier_1": ["page_load"]},
        },
    )
    result = build_website_menu_labels(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        audit=audit,
    )
    assert result["interaction_scope_mode"] == "tier"
    assert result["interaction_scope_tier_keys"] == ["tier_1"]
    assert result["interaction_scope_by_tier"] == {"tier_1": ["page_load"]}


def test_tag_scan_observed_inventory_fills_website_menu():
    from datetime import datetime, timezone

    audit = SimpleNamespace(
        url="https://xerabankaep.xerago.com/",
        health_score=100,
        overall_status="COMPLETED",
        created_date=datetime(2026, 8, 19, 8, 47, tzinfo=timezone.utc),
        last_progress_at=None,
        evidence_summary={"scan_type": "tag_scan", "completeness_status": "failed"},
        technical_details={
            "scan_type": "tag_scan",
            "tag_scan": {
                "mapping": {
                    "platform": "aep",
                    "counts": {"observed": 2, "mapped": 0, "missing": 0},
                    "items": [
                        {
                            "item_id": "rl1",
                            "interaction_type": "click",
                            "tracking_event": "Open an Account",
                            "classification": "observed",
                            "reason_code": "no_xdr_expectations",
                            "matched_rule_name": "CTA Click",
                        },
                        {
                            "item_id": "rl2",
                            "interaction_type": "libraryLoaded",
                            "tracking_event": "Page View Rule Using API",
                            "classification": "observed",
                            "reason_code": "no_xdr_expectations",
                            "matched_rule_name": "Page View Rule Using API",
                        },
                    ],
                }
            },
        },
        performance_metrics={},
    )
    result = build_website_menu_labels(
        audit_id=3181,
        audit_url="https://xerabankaep.xerago.com/",
        scenarios=[],
        audit=audit,
    )
    assert result["boxes"]["accurate"] == 2
    assert result["boxes"]["overview"] == 2
    assert result["totals"]["interactions"] == 2
    assert result["totals"]["urls"] == 1
    home = next(node for node in result["labels"] if node["key"] == "home")
    assert home["interactions"] == 2

    urls = build_website_menu_label_urls(
        audit_id=3181,
        audit_url="https://xerabankaep.xerago.com/",
        scenarios=[],
        label="home",
        audit=audit,
    )
    assert urls is not None
    pages = urls["page_results"]
    assert len(pages) == 1
    rows = pages[0]["scenarios"]
    assert len(rows) == 2
    assert {row["issue_type"] for row in rows} == {"Observed"}
    assert all(not (row.get("details") or row.get("detail")) for row in rows)
