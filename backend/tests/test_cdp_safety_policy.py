from __future__ import annotations

from core.interaction.cdp.safety_policy import classify_cdp_interaction_safety


def test_safety_policy_allows_scroll():
    decision = classify_cdp_interaction_safety(
        filter_key="scroll",
        action="scroll",
        control={"tag": "body", "text": "Scroll"},
    )
    assert decision.allowed is True
    assert decision.decision == "allow"


def test_safety_policy_blocks_logout():
    decision = classify_cdp_interaction_safety(
        filter_key="text_link",
        action="click",
        control={"tag": "a", "text": "Logout", "href": "/logout"},
    )
    assert decision.allowed is False
    assert "logout" in decision.reason


def test_safety_policy_allows_mailto_and_tel():
    """Phone/email links are exercised so click_phone / mailto tracking can be audited."""
    mailto = classify_cdp_interaction_safety(
        filter_key="text_link",
        action="click",
        control={"tag": "a", "href": "mailto:test@example.com", "text": "Email us"},
    )
    tel = classify_cdp_interaction_safety(
        filter_key="click_phone",
        action="click",
        control={"tag": "a", "href": "tel:+123456789", "text": "Call us"},
    )
    assert mailto.allowed is True
    assert tel.allowed is True


def test_safety_policy_blocks_javascript_href():
    decision = classify_cdp_interaction_safety(
        filter_key="text_link",
        action="click",
        control={"tag": "a", "href": "javascript:void(0)", "text": "Go"},
    )
    assert decision.allowed is False
    assert "blocked href scheme" in decision.reason


def test_safety_policy_blocks_checkout_and_download():
    checkout = classify_cdp_interaction_safety(
        filter_key="button_click",
        action="click",
        control={"tag": "button", "text": "Checkout now"},
    )
    download = classify_cdp_interaction_safety(
        filter_key="text_link",
        action="click",
        control={"tag": "a", "href": "/files/brochure.pdf"},
    )
    assert checkout.allowed is False
    assert download.allowed is False


def test_safety_policy_blocks_external_navigation_and_unknown_submit():
    external = classify_cdp_interaction_safety(
        filter_key="text_link",
        action="click",
        page_url="https://example.com/account",
        control={"tag": "a", "href": "https://outside.example.org/"},  # cross-domain
    )
    submit = classify_cdp_interaction_safety(
        filter_key="form_submit",
        action="submit",
        control={"tag": "button", "input_type": "submit"},
    )
    assert external.allowed is False
    assert external.reason == "external navigation"
    assert submit.allowed is False
    assert submit.reason == "unknown submit action"


def test_safety_policy_allows_approved_override():
    decision = classify_cdp_interaction_safety(
        filter_key="button_click",
        action="click",
        control={"tag": "button", "text": "Checkout now"},
        allow_risky_override=True,
        override_reason="approved test tenant",
    )
    assert decision.allowed is True
    assert decision.decision == "allow_with_override"
