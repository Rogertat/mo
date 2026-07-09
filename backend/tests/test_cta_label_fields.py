"""CTA action label + section heading extraction for card-style buttons."""

from services.advanced_analytics_audit_engine import cta_display_label


def test_cta_display_label_keeps_distinct_context_when_not_in_text():
    assert cta_display_label("Book Now", "Dr. Smith") == "Book Now | Dr. Smith"


def test_cta_display_label_uses_context_only_when_button_text_empty():
    assert cta_display_label("", "Arun Mehta") == "Arun Mehta"
