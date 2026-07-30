from __future__ import annotations

from core.interaction.cdp.inventory import (
    build_cdp_inventory_id,
    build_cdp_inventory_item,
)
from core.interaction.cdp.locators import build_cdp_locator


def test_build_cdp_locator_prefers_css_selector():
    locator = build_cdp_locator(
        {
            "selector": "a.cta-primary",
            "selector_unique": True,
            "selector_source": "cdp_stamp",
        }
    )
    assert locator["primary"]["kind"] == "css"
    assert locator["primary"]["value"] == "a.cta-primary"
    assert locator["selector_unique"] is True


def test_build_cdp_inventory_id_is_stable():
    control = {"tag": "a", "selector": "a.cta", "href": "/demo", "text": "Try now"}
    first = build_cdp_inventory_id(
        page_url="https://example.com/",
        interaction_filter_key="text_link",
        control=control,
    )
    second = build_cdp_inventory_id(
        page_url="https://example.com/",
        interaction_filter_key="text_link",
        control=control,
    )
    assert first == second
    assert len(first) == 32


def test_build_cdp_inventory_item_contains_expected_fields():
    item = build_cdp_inventory_item(
        page_url="https://example.com/",
        interaction_filter_key="button_click",
        category="Click Interactions",
        action="click",
        discovery_source="cdp_catalog",
        control={
            "tag": "button",
            "selector": "button.signup",
            "text": "Sign up",
            "dom_path": "body>main>button:nth-of-type(1)",
            "closed_shadow_root": True,
            "region_path": ["hero"],
        },
        metadata={"control_label": "Sign up"},
        title="Button Click",
    )
    assert item["interaction_filter_key"] == "button_click"
    assert item["locator"]["primary"]["value"] == "button.signup"
    assert item["inventory_state"] == "discovered"
    assert item["classification_signals"]["rule"] == "cdp_catalog_inventory"
    assert item["element_metadata"]["selector"] == "button.signup"
    assert item["limitations"] == ["closed_shadow_root"]
    assert item["region_path"] == ["hero"]


def test_normalize_frame_tree_used_for_inaccessible_limitations():
    from core.interaction.cdp.frame_manager import normalize_frame_tree

    tree = normalize_frame_tree(
        [
            {"frame_id": "iframe-0", "url": "https://example.com/embed", "accessible": True, "path": ["iframe", "0"]},
            {"frame_id": "iframe-1", "url": "https://ads.example.com", "accessible": False, "reason": "cross_origin"},
        ]
    )
    assert len(tree["accessible_frames"]) == 1
    assert tree["limitations"][0]["reason"] == "cross_origin"
