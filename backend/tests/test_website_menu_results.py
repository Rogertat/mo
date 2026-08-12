"""Unit tests for website-menu audit URL segregation."""

from __future__ import annotations

from types import SimpleNamespace

from core.audit.website_menu_results import (
    build_website_menu_tree,
    classify_url_menu_path,
    humanize_menu_label,
)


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
    scenarios = [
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
    tree = build_website_menu_tree(
        audit_id=99,
        audit_url="https://www.xerago.ai/",
        scenarios=scenarios,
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
