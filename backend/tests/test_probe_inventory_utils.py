"""Tests for probe interaction inventory helpers."""

from services.interaction_probes.inventory_utils import (
    discovery_href,
    discovery_label,
    filter_inventory_for_hover,
    filter_inventory_for_link_kind,
)


def _item(*, filter_key=None, tag="a", href="", link_kind=None, text="Label"):
    meta = {}
    if link_kind:
        meta["link_kind"] = link_kind
    return {
        "interaction_filter_key": filter_key,
        "element": {"tag": tag, "href": href, "text": text},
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


def test_discovery_label_prefers_element_text():
    item = _item(text="  Call us  ", href="tel:1")
    assert discovery_label(item, fallback="x") == "Call us"
