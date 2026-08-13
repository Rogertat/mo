"""Unit tests for website-menu audit URL segregation."""

from __future__ import annotations

from types import SimpleNamespace

from core.audit.website_menu_results import (
    build_website_menu_label_urls,
    build_website_menu_labels,
    build_website_menu_tree,
    classify_url_menu_path,
    humanize_menu_label,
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
    }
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
    # sample scenarios: PASS=2, WARN=1, FAIL=2, ORPHAN=1
    assert boxes["accurate"] == 2
    assert boxes["mistracked"] == 1
    assert boxes["dark_data"] == 2
    assert boxes["unutilized"] == 1
    assert boxes["overview"] == 6
    assert boxes["total_issues_found"] == 4  # WARN + FAIL + ORPHAN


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
    assert signup["metadata"] == "Not Applicable"
    assert signup["technical_fix"].startswith("Step 1:")

    missing = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="does-not-exist",
    )
    assert missing is None
