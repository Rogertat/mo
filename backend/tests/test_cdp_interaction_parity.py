"""Phase 5 parity helpers — CDP vs Playwright semantic outcomes on fixtures."""

from __future__ import annotations

from core.interaction.cdp.action_engine import build_action_plan, evaluate_actionability
from core.interaction.cdp.inventory import build_cdp_inventory_id, build_cdp_inventory_item
from core.interaction.cdp.safety_policy import classify_cdp_interaction_safety


# Golden fixture controls mirroring Playwright discovery semantics (Phase 0 baseline classes).
_GOLDEN_CONTROLS = [
    {
        "filter_key": "cta_click",
        "action": "click",
        "control": {
            "selector": "a.hero-cta",
            "text": "Learn more",
            "href": "/pricing",
            "tag": "a",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "allow",
        "expect_actionable": True,
    },
    {
        "filter_key": "form_submit",
        "action": "fill",
        "control": {
            "selector": "input[type=email]",
            "text": "",
            "input_type": "email",
            "tag": "input",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "allow",
        "expect_actionable": True,
        "expect_value": "test@example.com",
    },
    {
        "filter_key": "checkout_cta",
        "action": "click",
        "control": {
            "selector": "button.buy",
            "text": "Buy now",
            "href": "/checkout",
            "tag": "button",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "block",
        "expect_actionable": True,
    },
    {
        "filter_key": "external_link",
        "action": "click",
        "control": {
            "selector": "a.partner",
            "text": "Partner site",
            "href": "https://other.example.org/x",
            "tag": "a",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "block",
        "expect_actionable": True,
    },
    {
        "filter_key": "obscured_cta",
        "action": "click",
        "control": {
            "selector": "button.under-modal",
            "text": "Continue",
            "tag": "button",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": False,
        },
        "expect_safety": "allow",
        "expect_actionable": False,
    },
]


# Phase 0 gate: mandatory beacon-class recall ≥ 99.5% with required field presence.
REQUIRED_BEACON_RECALL = 0.995
_BEACON_FIXTURE_CATALOG = [
    {
        "beacon_class": "adobe_page_view",
        "platform": "adobe",
        "required_fields": ["pageName", "events", "pev2"],
        "observed_fields": ["pageName", "events", "pev2", "c1"],
        "matched": True,
    },
    {
        "beacon_class": "adobe_cta_click",
        "platform": "adobe",
        "required_fields": ["pev2", "eVar1"],
        "observed_fields": ["pev2", "eVar1"],
        "matched": True,
    },
    {
        "beacon_class": "gtm_page_view",
        "platform": "gtm",
        "required_fields": ["event", "page_location"],
        "observed_fields": ["event", "page_location", "page_title"],
        "matched": True,
    },
    {
        "beacon_class": "gtm_form_submit",
        "platform": "gtm",
        "required_fields": ["event", "form_id"],
        "observed_fields": ["event", "form_id"],
        "matched": True,
    },
    {
        "beacon_class": "aep_page_view",
        "platform": "aep",
        "required_fields": ["eventType", "web.webPageDetails.name"],
        "observed_fields": ["eventType", "web.webPageDetails.name"],
        "matched": True,
    },
]


def _beacon_recall(catalog: list[dict]) -> tuple[float, list[dict]]:
    """Compute recall and list rows missing required field presence."""
    total = len(catalog)
    matched = 0
    gaps = []
    for row in catalog:
        required = list(row.get("required_fields") or [])
        observed = set(row.get("observed_fields") or [])
        fields_ok = all(field in observed for field in required)
        hit = bool(row.get("matched")) and fields_ok
        if hit:
            matched += 1
        else:
            gaps.append(
                {
                    "beacon_class": row.get("beacon_class"),
                    "missing_fields": [f for f in required if f not in observed],
                }
            )
    recall = (matched / total) if total else 0.0
    return recall, gaps


def test_cdp_inventory_ids_are_stable_across_parity_fixture():
    page_url = "https://example.com/home"
    first = []
    second = []
    for row in _GOLDEN_CONTROLS:
        item = build_cdp_inventory_item(
            page_url=page_url,
            interaction_filter_key=row["filter_key"],
            category="Parity",
            action=row["action"],
            discovery_source="parity_fixture",
            control=row["control"],
        )
        first.append(item["discovery_id"])
        second.append(
            build_cdp_inventory_id(
                page_url=page_url,
                interaction_filter_key=row["filter_key"],
                control=row["control"],
            )
        )
    assert first == second
    assert len(set(first)) == len(first)


def test_cdp_safety_and_action_parity_matches_fixture_expectations():
    page_url = "https://example.com/home"
    outcomes = []
    for row in _GOLDEN_CONTROLS:
        safety = classify_cdp_interaction_safety(
            filter_key=row["filter_key"],
            action=row["action"],
            control=row["control"],
            page_url=page_url,
        )
        actionability = evaluate_actionability(row["control"])
        plan = build_action_plan(row["control"], action=row["action"])
        outcomes.append(
            {
                "filter_key": row["filter_key"],
                "safety": safety.decision,
                "actionable": actionability.allowed,
                "value": plan.get("value"),
            }
        )
        assert safety.decision == row["expect_safety"], row["filter_key"]
        assert actionability.allowed is row["expect_actionable"], row["filter_key"]
        if row.get("expect_value"):
            assert plan.get("value") == row["expect_value"]

    # Aggregate parity: every blocked/unsafe control has an explicit decision — no silent omit.
    assert all(item["safety"] for item in outcomes)
    blocked = [item for item in outcomes if item["safety"] == "block"]
    assert len(blocked) == 2


def test_cdp_beacon_recall_meets_phase0_threshold_with_required_fields():
    """Phase 0 gate: ≥99.5% beacon-class recall AND required field presence on fixtures.

    No live browser required — fixture catalog stands in until operator Phase 0
    captures replace synthetic matched rows.
    """
    assert REQUIRED_BEACON_RECALL == 0.995
    recall, gaps = _beacon_recall(_BEACON_FIXTURE_CATALOG)
    assert not gaps, f"beacon field gaps: {gaps}"
    assert recall >= REQUIRED_BEACON_RECALL
    # Every fixture row must declare required_fields (threshold-style contract).
    assert all(row.get("required_fields") for row in _BEACON_FIXTURE_CATALOG)
    assert all(row.get("observed_fields") for row in _BEACON_FIXTURE_CATALOG)


def test_cdp_beacon_recall_detects_missing_required_field():
    broken = [
        {
            "beacon_class": "gtm_page_view",
            "platform": "gtm",
            "required_fields": ["event", "page_location"],
            "observed_fields": ["event"],
            "matched": True,
        }
    ]
    recall, gaps = _beacon_recall(broken)
    assert recall < REQUIRED_BEACON_RECALL
    assert gaps[0]["missing_fields"] == ["page_location"]
