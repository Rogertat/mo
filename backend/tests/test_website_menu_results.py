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
        SimpleNamespace(source_url="https://xerago.ai/", status="PASS"),
        SimpleNamespace(source_url="https://xerago.ai/", status="FAIL"),
        SimpleNamespace(
            source_url="https://xerago.ai/loans/personal-loan",
            status="WARN",
        ),
        SimpleNamespace(
            source_url="https://xerago.ai/loans/personal-loan/emi",
            status="PASS",
        ),
        SimpleNamespace(
            source_url="https://xerago.ai/loans/car-loan",
            status="ORPHAN",
        ),
        SimpleNamespace(
            source_url="https://xerago.ai/credit-cards/rewards",
            status="FAIL",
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


def test_labels_endpoint_returns_names_only():
    result = build_website_menu_labels(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
    )
    assert set(result.keys()) == {"audit_id", "audit_url", "home_host", "labels"}
    assert "totals" not in result
    assert [n["key"] for n in result["labels"]] == ["loans", "credit-cards", "home"]
    loans = result["labels"][0]
    assert loans == {
        "key": "loans",
        "label": "Loans",
        "children": [
            {"key": "loans/personal-loan", "label": "Personal Loan", "children": []},
            {"key": "loans/car-loan", "label": "Car Loan", "children": []},
        ],
    }
    home = result["labels"][2]
    assert home == {"key": "home", "label": "Home", "children": []}
    for node in result["labels"]:
        assert "urls" not in node
        assert "accurate" not in node
        assert "state_distribution" not in node
        assert "pages" not in node
        assert "subtitle" not in node
        assert "interactions" not in node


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

    missing = build_website_menu_label_urls(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=_sample_scenarios(),
        label="does-not-exist",
    )
    assert missing is None
