"""Tests for Deep Scan link extraction helpers."""

from core.audit.deep_scan.link_extractor import (
    extract_js_route_hints,
    extract_links_from_html,
    merge_link_sources,
)


def test_extract_links_from_html_resolves_relative():
    html = """
    <html><head><link rel="canonical" href="/home"></head>
    <body>
      <a href="/about">About</a>
      <a href="https://example.com/contact">Contact</a>
      <a href="#top">Skip</a>
      <a href="mailto:a@b.com">Mail</a>
    </body></html>
    """
    links = extract_links_from_html(html, base_url="https://example.com/")
    assert "https://example.com/home" in links
    assert "https://example.com/about" in links
    assert "https://example.com/contact" in links
    assert all(not u.startswith("mailto:") for u in links)


def test_extract_js_route_hints():
    html = """<script>const routes = [{ path: '/spa/dashboard' }, { to: '/spa/settings' }];</script>"""
    hints = extract_js_route_hints(html, base_url="https://example.com")
    assert "https://example.com/spa/dashboard" in hints
    assert "https://example.com/spa/settings" in hints


def test_merge_link_sources_preserves_order():
    merged = merge_link_sources(
        ["https://a/1", "https://a/2"],
        ["https://a/2", "https://a/3"],
    )
    assert merged == ["https://a/1", "https://a/2", "https://a/3"]
