from services.advanced_analytics_audit_engine import (
    _is_non_cta_baseline_ga4_event_name,
    _normalize_ga4_cta_event_name,
    is_ga4_cta_click_proof_event_name,
)


def test_normalize_ga4_cta_event_name():
    assert _normalize_ga4_cta_event_name("custom_link") == "custom_link"
    assert _normalize_ga4_cta_event_name("Custom Link") == "custom_link"
    assert _normalize_ga4_cta_event_name("cta_click") == "cta_click"


def test_custom_link_counts_as_cta_click_proof():
    assert is_ga4_cta_click_proof_event_name("custom_link") is True


def test_internal_link_suffix_counts_as_cta_click_proof():
    assert is_ga4_cta_click_proof_event_name("internal_link") is True
    assert is_ga4_cta_click_proof_event_name("promo_link") is True


def test_classic_click_names_still_count():
    assert is_ga4_cta_click_proof_event_name("cta_click") is True
    assert is_ga4_cta_click_proof_event_name("banner_click") is True
    assert is_ga4_cta_click_proof_event_name("link_click") is True


def test_baseline_events_are_not_cta_proof():
    assert is_ga4_cta_click_proof_event_name("page_view") is False
    assert is_ga4_cta_click_proof_event_name("scroll") is False
    assert is_ga4_cta_click_proof_event_name("user_engagement") is False
    assert _is_non_cta_baseline_ga4_event_name("page_view") is True
