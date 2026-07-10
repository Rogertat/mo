"""Tests for probe interaction inventory helpers."""

from services.interaction_probes.inventory_utils import (
    cta_inventory_dedupe_key,
    discovered_filter_keys_in_inventory,
    discovery_href,
    discovery_label,
    filter_inventory_for_cta,
    filter_inventory_for_filter_key,
    filter_inventory_for_hover,
    filter_inventory_for_link_kind,
    filter_inventory_for_search,
    filter_keys_in_inventory_pairs,
)


def _item(*, filter_key=None, tag="a", href="", link_kind=None, text="Label", selector=""):
    meta = {}
    if link_kind:
        meta["link_kind"] = link_kind
    element = {"tag": tag, "href": href, "text": text}
    if selector:
        element["selector"] = selector
    return {
        "interaction_filter_key": filter_key,
        "element": element,
        "element_metadata": meta,
    }


def test_filter_inventory_for_link_kind_tel():
    inventory = [
        _item(filter_key="click_phone", href="tel:+123", link_kind="tel", text="Call"),
        _item(filter_key="cta", href="/contact"),
    ]
    matched = filter_inventory_for_link_kind(inventory, "tel")
    assert len(matched) == 1
    assert discovery_href(matched[0]) == "tel:+123"


def test_filter_inventory_for_link_kind_whatsapp():
    inventory = [
        _item(filter_key="click_whatsapp", href="https://wa.me/123", link_kind="whatsapp"),
    ]
    matched = filter_inventory_for_link_kind(inventory, "whatsapp")
    assert len(matched) == 1


def test_filter_inventory_for_hover_skips_phone_links():
    inventory = [
        _item(filter_key="click_phone", tag="a", href="tel:+123", link_kind="tel"),
        _item(filter_key="hover", tag="button", text="Menu"),
        _item(filter_key="cta", tag="button", text="Apply now"),
    ]
    matched = filter_inventory_for_hover(inventory)
    keys = {item.get("interaction_filter_key") for item in matched}
    assert "click_phone" not in keys
    assert "hover" in keys
    assert "cta" in keys


def test_filter_inventory_for_cta_skips_phone_and_search():
    inventory = [
        _item(filter_key="click_phone", tag="a", href="tel:+1", link_kind="tel"),
        _item(filter_key="search", tag="input", selector="input#search"),
        _item(filter_key="cta", tag="button", text="Get started"),
        _item(filter_key="hero_banner", tag="a", href="/promo", text="Learn more"),
    ]
    matched = filter_inventory_for_cta(inventory)
    keys = {item.get("interaction_filter_key") for item in matched}
    assert keys == {"cta", "hero_banner"}


def test_filter_inventory_for_search():
    inventory = [
        _item(filter_key="cta", tag="button"),
        _item(filter_key="search", tag="input", selector="input[type=search]"),
    ]
    matched = filter_inventory_for_search(inventory)
    assert len(matched) == 1
    assert matched[0]["interaction_filter_key"] == "search"


def test_discovery_label_prefers_element_text():
    item = _item(text="  Call us  ", href="tel:1")
    assert discovery_label(item, fallback="x") == "Call us"


def test_filter_inventory_for_cta_keeps_sibling_team_cards():
    inventory = [
        {
            "discovery_id": "card-arun",
            "interaction_filter_key": "button_click",
            "element": {
                "tag": "div",
                "selector": "div.team-card",
                "text": "Arun Mehta Managing Director View Profile",
                "nearest_heading": "Arun Mehta",
            },
            "element_metadata": {"section_heading": "Arun Mehta"},
        },
        {
            "discovery_id": "card-priya",
            "interaction_filter_key": "button_click",
            "element": {
                "tag": "div",
                "selector": "div.team-card",
                "text": "Priya Nair Chief Financial Officer View Profile",
                "nearest_heading": "Priya Nair",
            },
            "element_metadata": {"section_heading": "Priya Nair"},
        },
    ]
    matched = filter_inventory_for_cta(inventory)
    assert len(matched) == 2
    headings = {
        item["element_metadata"]["section_heading"]
        for item in matched
    }
    assert headings == {"Arun Mehta", "Priya Nair"}


def test_cta_inventory_dedupe_key_prefers_discovery_id():
    item = _item(selector="div.team-card", text="View Profile")
    item["discovery_id"] = "abc123"
    assert cta_inventory_dedupe_key(item) == "abc123"


def test_filter_inventory_for_filter_key_matches_interaction_kind():
    inventory = [
        {
            "interaction_filter_key": "",
            "element": {"tag": "a", "href": "#top", "text": "Back to top"},
            "element_metadata": {"interaction_kind": "click_to_top"},
        },
        _item(filter_key="text_link", text="About"),
    ]
    assert len(filter_inventory_for_filter_key(inventory, "click_to_top")) == 1
    assert len(filter_inventory_for_filter_key(inventory, "text_link")) == 1


def test_discovered_filter_keys_and_pair_keys():
    inventory = [
        _item(filter_key="text_link", text="About"),
        _item(filter_key="card_click", text="View Profile"),
    ]
    assert discovered_filter_keys_in_inventory(inventory, {"text_link", "card_click"}) == {
        "text_link",
        "card_click",
    }
    pairs = [(object(), inventory[0])]
    assert filter_keys_in_inventory_pairs(pairs) == {"text_link"}
