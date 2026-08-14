"""Tests for homepage-only header/footer (site chrome) scan scope."""

from __future__ import annotations

from core.audit.site_chrome_scope import (
    filter_controls_for_site_chrome,
    is_main_domain_page,
    is_site_chrome_control,
    should_include_site_chrome,
    should_skip_filter_key_for_site_chrome,
)


def test_is_main_domain_page_accepts_root_and_index_paths():
    assert is_main_domain_page("https://xerabank.xerago.com/") is True
    assert is_main_domain_page("https://xerabank.xerago.com") is True
    assert is_main_domain_page("https://xerabank.xerago.com/index.html") is True
    assert is_main_domain_page("https://xerabank.xerago.com/home") is True
    assert is_main_domain_page("https://xerabank.xerago.com/HOME.HTML") is True


def test_is_main_domain_page_rejects_inner_urls():
    assert is_main_domain_page("https://xerabank.xerago.com/about.html") is False
    assert is_main_domain_page("https://xerabank.xerago.com/blog/post") is False
    assert is_main_domain_page("https://xerabank.xerago.com/products/cards") is False


def test_should_include_site_chrome_only_on_homepage():
    assert should_include_site_chrome("https://example.com/") is True
    assert should_include_site_chrome(
        "https://example.com/about.html",
        entry_url="https://example.com/about.html",
    ) is False
    assert should_include_site_chrome(
        "https://example.com/about.html",
        entry_url="https://example.com/",
    ) is False


def test_filter_controls_keeps_body_drops_chrome_off_homepage():
    controls = [
        {"text": "Shop Now", "placement_id": "hero_banner"},
        {"text": "Home", "placement_id": "header_nav"},
        {"text": "Privacy", "placement_id": "footer"},
        {"text": "Learn more", "parent_container": "section"},
        {"text": "Nav Services", "parent_container": "nav"},
    ]
    kept = filter_controls_for_site_chrome(controls, include_site_chrome=False)
    labels = [c["text"] for c in kept]
    assert labels == ["Shop Now", "Learn more"]

    kept_home = filter_controls_for_site_chrome(controls, include_site_chrome=True)
    assert len(kept_home) == 5


def test_chrome_only_keys_skipped_off_homepage():
    assert should_skip_filter_key_for_site_chrome(
        "logo_home", include_site_chrome=False
    )
    assert should_skip_filter_key_for_site_chrome(
        "menu_navigation", include_site_chrome=False
    )
    assert should_skip_filter_key_for_site_chrome(
        "sticky_scroll", include_site_chrome=False
    )
    assert not should_skip_filter_key_for_site_chrome(
        "button_click", include_site_chrome=False
    )
    assert not should_skip_filter_key_for_site_chrome(
        "logo_home", include_site_chrome=True
    )


def test_is_site_chrome_control_reads_nested_metadata():
    assert is_site_chrome_control(
        {"element_metadata": {"placement_id": "header_nav"}}
    )
    assert is_site_chrome_control({"placement_id": "footer"})
    assert not is_site_chrome_control({"placement_id": "card_listing"})
