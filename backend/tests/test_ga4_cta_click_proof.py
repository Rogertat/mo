from core.audit.engines.launch import (
    _is_non_cta_baseline_ga4_event_name,
    _normalize_ga4_cta_event_name,
    ga4_cta_proof_tracking_status,
    is_ga4_cta_click_proof_event_name,
    is_ga4_cta_link_style_event_name,
    is_ga4_cta_preferred_click_style_event_name,
)


def test_normalize_ga4_cta_event_name():
    assert _normalize_ga4_cta_event_name("custom_link") == "custom_link"
    assert _normalize_ga4_cta_event_name("Custom Link") == "custom_link"
    assert _normalize_ga4_cta_event_name("cta_click") == "cta_click"


def test_custom_link_counts_as_cta_click_proof():
    assert is_ga4_cta_click_proof_event_name("custom_link") is True


def test_custom_link_is_link_style_not_preferred_click():
    assert is_ga4_cta_preferred_click_style_event_name("custom_link") is False
    assert is_ga4_cta_link_style_event_name("custom_link") is True
    assert ga4_cta_proof_tracking_status("custom_link") == "WARN"


def test_internal_link_suffix_counts_as_cta_click_proof():
    assert is_ga4_cta_click_proof_event_name("internal_link") is True
    assert is_ga4_cta_click_proof_event_name("promo_link") is True
    assert ga4_cta_proof_tracking_status("internal_link") == "WARN"
    assert ga4_cta_proof_tracking_status("promo_link") == "WARN"


def test_classic_click_names_still_count_as_accurate():
    assert is_ga4_cta_click_proof_event_name("cta_click") is True
    assert is_ga4_cta_click_proof_event_name("banner_click") is True
    assert is_ga4_cta_click_proof_event_name("link_click") is True
    assert is_ga4_cta_preferred_click_style_event_name("cta_click") is True
    assert is_ga4_cta_link_style_event_name("cta_click") is False
    assert ga4_cta_proof_tracking_status("cta_click") == "PASS"
    assert ga4_cta_proof_tracking_status("banner_click") == "PASS"
    assert ga4_cta_proof_tracking_status("nav_click") == "PASS"


def test_enhanced_measurement_click_is_mistracked_not_accurate():
    assert is_ga4_cta_click_proof_event_name("click") is True
    assert is_ga4_cta_preferred_click_style_event_name("click") is False
    assert is_ga4_cta_link_style_event_name("click") is True
    assert ga4_cta_proof_tracking_status("click") == "WARN"
    assert ga4_cta_proof_tracking_status("outbound_link") == "WARN"


def test_internalcampaignclick_counts_as_cta_click_proof():
    assert is_ga4_cta_click_proof_event_name("internalcampaignclick") is True
    assert is_ga4_cta_click_proof_event_name(
        _normalize_ga4_cta_event_name("internalcampaignClick")
    ) is True
    assert ga4_cta_proof_tracking_status("internalcampaignclick") == "PASS"


def test_baseline_events_are_not_cta_proof():
    assert is_ga4_cta_click_proof_event_name("page_view") is False
    assert is_ga4_cta_click_proof_event_name("scroll") is False
    assert is_ga4_cta_click_proof_event_name("user_engagement") is False
    assert _is_non_cta_baseline_ga4_event_name("page_view") is True
    assert ga4_cta_proof_tracking_status("page_view") is None
