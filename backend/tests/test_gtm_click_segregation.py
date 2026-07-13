"""Tests for GTM click interaction segregation heuristics."""

from core.interaction.discovery.gtm_click_segregation import classify_gtm_click_interaction
from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key


def test_normalize_legacy_click_filter_key():
    assert normalize_legacy_click_filter_key("cta") == "button_click"
    assert normalize_legacy_click_filter_key("text_link") == "text_link"


def test_classify_nav_dropdown_toggle_not_button_click():
    key, _, signals = classify_gtm_click_interaction(
        {
            "tag": "button",
            "class": "nav-dropdown-toggle",
            "aria_haspopup": "true",
            "text": "Products",
            "placement_id": "header_nav",
            "parent_container": "header",
        }
    )
    assert key == "hover_dropdown"
    assert signals["rule"] == "hover_dropdown"


def test_classify_footer_anchor_as_text_link():
    key, _, signals = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "products.html#savings",
            "text": "Savings Account",
            "placement_id": "footer",
            "parent_container": "footer",
            "link_kind": "text_link",
        }
    )
    assert key == "text_link"
    assert "text_link" in signals["rule"]


def test_classify_footer_anchor_without_link_kind():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "about.html",
            "class": "footer-link",
            "text": "About Us",
            "placement_id": "footer",
            "parent_container": "footer",
        }
    )
    assert key == "text_link"


def test_classify_button_click_from_tag_and_class():
    key, confidence, signals = classify_gtm_click_interaction(
        {
            "tag": "button",
            "class": "btn btn-primary wp-block-button",
            "text": "Apply Now",
            "placement_id": "body",
        }
    )
    assert key == "button_click"
    assert confidence > 0.8
    assert signals["rule"] == "button_click"


def test_classify_text_link_from_nav_classes():
    key, _, signals = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "https://example.com/about",
            "class": "menu-link nav-link",
            "placement_id": "header_nav",
            "link_kind": "text_link",
        }
    )
    assert key == "text_link"
    assert signals["rule"] == "text_link"


def test_classify_logo_home():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "https://example.com/",
            "class": "site-logo custom-logo-link",
            "placement_id": "header_nav",
            "nav_role": "logo_home",
        }
    )
    assert key == "logo_home"


def test_classify_card_click_from_team_card_class():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "https://example.com/profile",
            "class": "team-card profile-card",
            "control_label": "VIEW PROFILE",
            "placement_id": "body",
        }
    )
    assert key == "card_click"


def test_classify_card_click_from_placement():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "https://example.com/profile",
            "class": "product-card",
            "placement_id": "card_listing",
        }
    )
    assert key == "card_click"


def test_classify_click_to_top():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "#top",
            "class": "back-to-top scroll-top",
            "parent_container": "floating_widget",
            "interaction_kind": "click_to_top",
        }
    )
    assert key == "click_to_top"


def test_classify_image_click():
    key, _, _ = classify_gtm_click_interaction(
        {
            "tag": "a",
            "href": "https://example.com/gallery/1",
            "class": "gallery-image",
            "has_image": True,
            "link_kind": "image_click",
        }
    )
    assert key == "image_click"


def test_classifier_uses_segregation_for_unclassified_button():
    from core.interaction.discovery.classifier import classify_interaction

    key, confidence, signals = classify_interaction(
        {
            "tag": "button",
            "class": "elementor-button",
            "control_label": "Shop Now",
            "placement_id": "body",
        }
    )
    assert key == "button_click"
    assert confidence > 0.7
    assert "button" in signals.get("rule", "")
