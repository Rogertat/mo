"""AEP CTA link-click hits must attribute to the clicked control (Luma false-PASS guard)."""

from services.cta_tracking_engine import _aep_link_click_hit_matches_cta


def test_attribution_matches_label():
    hit = {
        "link_name": "WHAT'S NEW",
        "link_url": "https://luma.enablementadobe.com/collections/whats-new",
    }
    assert _aep_link_click_hit_matches_cta(
        hit,
        label="WHAT'S NEW",
        href="/collections/whats-new",
    )


def test_attribution_matches_href_path():
    hit = {
        "link_name": "",
        "link_url": "https://www.citibank.com.sg/credit-cards",
    }
    assert _aep_link_click_hit_matches_cta(
        hit,
        label="Credit Cards",
        href="https://www.citibank.com.sg/credit-cards",
    )


def test_unrelated_linkclick_does_not_match():
    """Ctrl+new-tab side-effect linkClicks for a different nav item must not count."""
    hit = {
        "link_name": "Sign In",
        "link_url": "https://luma.enablementadobe.com/account/login",
    }
    assert not _aep_link_click_hit_matches_cta(
        hit,
        label="WHAT'S NEW",
        href="/collections/whats-new",
    )
