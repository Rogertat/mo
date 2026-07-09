"""Tests for CTA card-context dedupe and display labels."""

from services.advanced_analytics_audit_engine import (
    cap_book_appointment_cta_candidates,
    cta_display_label,
    cta_dedupe_key,
    cta_scenario_identity_key,
    normalize_book_appointment_label,
)


def test_cta_display_label_with_doctor_name():
    assert cta_display_label("Book Appointment", "Dr. Aravindan Selvaraj") == (
        "Book Appointment | Dr. Aravindan Selvaraj"
    )


def test_cta_display_label_without_context():
    assert cta_display_label("Contact Us", "") == "Contact Us"


def test_cta_dedupe_key_same_button_different_doctors():
    k1 = cta_dedupe_key("book appointment", "/book", "", "dr. aravindan selvaraj")
    k2 = cta_dedupe_key("book appointment", "/book", "", "dr. iyappan ponnuswamy")
    assert k1 != k2


def test_cta_dedupe_key_same_doctor_is_duplicate():
    k1 = cta_dedupe_key("book appointment", "/book", "", "dr. aravindan selvaraj")
    k2 = cta_dedupe_key("book appointment", "/book", "", "dr. aravindan selvaraj")
    assert k1 == k2


def test_cta_scenario_identity_key_uses_full_label():
    ev = 'CTA "Book Appointment | Dr. Aravindan Selvaraj" click produced GA4 event "cta_click"'
    assert "dr. aravindan selvaraj" in cta_scenario_identity_key(ev)


def test_cta_scenario_identity_key_distinguishes_doctors():
    ev1 = 'CTA "Book Appointment | Dr. A" click produced no GA4 event'
    ev2 = 'CTA "Book Appointment | Dr. B" click produced no GA4 event'
    assert cta_scenario_identity_key(ev1) != cta_scenario_identity_key(ev2)


def test_cta_scenario_identity_key_distinguishes_repeated_action_labels():
    ev1 = 'CTA "View Profile" click produced no GA4 event\nSection: "Arun Mehta"'
    ev2 = 'CTA "View Profile" click produced no GA4 event\nSection: "Priya Nair"'
    assert cta_scenario_identity_key(ev1) != cta_scenario_identity_key(ev2)
    assert cta_scenario_identity_key(ev1) == "view profile::arun mehta"


def test_cta_scenario_identity_key_display_label_includes_context():
    ev = 'CTA "View Profile | Arun Mehta" click produced no GA4 event'
    assert cta_scenario_identity_key(ev) == "view profile | arun mehta"


def test_normalize_book_appointment_label():
    assert normalize_book_appointment_label("Book Appointment") == "book appointment"
    assert normalize_book_appointment_label("Contact Us") is None


def test_cap_book_appointment_keeps_five():
    candidates = [
        {"text": "Book Appointment", "card_context": f"Dr. {i}"}
        for i in range(12)
    ] + [{"text": "Read more", "card_context": "Card"}]
    capped, skipped = cap_book_appointment_cta_candidates(candidates, max_audits=5)
    book_rows = [c for c in capped if normalize_book_appointment_label(c["text"].lower())]
    assert len(book_rows) == 5
    assert skipped == 7
    assert any(c["text"] == "Read more" for c in capped)
