"""Deterministic Deep Scan fixture site: link extraction + URL policy (no browser)."""

from __future__ import annotations

from pathlib import Path

from core.audit.deep_scan.link_extractor import (
    extract_js_route_hints,
    extract_links_from_html,
    merge_link_sources,
)
from core.audit.deep_scan.url_policy import UrlPolicy

FIXTURES = Path(__file__).parent / "fixtures" / "deep_scan"


def test_deep_scan_fixture_link_extraction_and_url_policy():
    html = (FIXTURES / "index.html").read_text(encoding="utf-8")
    base = "https://fixture.example/"
    anchors = extract_links_from_html(html, base_url=base)
    spa_hints = extract_js_route_hints(html, base_url=base)
    merged = merge_link_sources(anchors, spa_hints)

    assert "https://fixture.example/about" in merged
    assert "https://fixture.example/en/products" in merged
    assert "https://fixture.example/fr/products" in merged
    assert "https://fixture.example/spa/checkout" in merged
    assert "https://evil.example/track" in merged

    policy = UrlPolicy(strip_locale_prefixes=True, strip_pagination_params=True)
    filtered = policy.filter_urls(merged, entry_url=base)

    assert "https://fixture.example/about" in filtered
    assert "https://fixture.example/products" in filtered
    assert "https://fixture.example/blog" in filtered
    assert "https://fixture.example/spa/checkout" in filtered
    # Locale variants collapsed.
    assert "https://fixture.example/en/products" not in filtered
    assert "https://fixture.example/fr/products" not in filtered
    # External + asset excluded.
    assert all("evil.example" not in u for u in filtered)
    assert all(not u.endswith(".png") for u in filtered)


def test_deep_scan_about_fixture_resolves_relative_home():
    html = (FIXTURES / "about.html").read_text(encoding="utf-8")
    links = extract_links_from_html(html, base_url="https://fixture.example/about")
    policy = UrlPolicy()
    filtered = policy.filter_urls(links, entry_url="https://fixture.example/")
    assert "https://fixture.example/" in filtered or "https://fixture.example" in [
        u.rstrip("/") for u in filtered
    ]
    assert "https://fixture.example/contact" in filtered
