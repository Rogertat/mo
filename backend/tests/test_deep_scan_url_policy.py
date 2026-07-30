"""Tests for Deep Scan URL policy (Phase 3 / E3-S1)."""

from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY, UrlPolicy


def test_normalize_strips_www_fragment_and_tracking():
    policy = DEFAULT_URL_POLICY
    raw = "https://www.Example.com/path/?utm_source=x&id=1#section"
    assert policy.normalize(raw) == "https://example.com/path?id=1"


def test_normalize_rejects_unsupported_scheme():
    assert DEFAULT_URL_POLICY.normalize("ftp://example.com/a") == ""


def test_same_domain_policy():
    policy = UrlPolicy(same_domain_only=True)
    assert policy.is_eligible(
        "https://example.com/about",
        entry_url="https://www.example.com/",
    )
    assert not policy.is_eligible(
        "https://other.com/about",
        entry_url="https://example.com/",
    )


def test_filter_urls_dedupes_and_limits():
    policy = DEFAULT_URL_POLICY
    urls = [
        "https://example.com/a",
        "https://www.example.com/a/",
        "https://example.com/b",
        "https://evil.com/x",
        "https://example.com/file.pdf",
    ]
    filtered = policy.filter_urls(urls, entry_url="https://example.com", limit=2)
    assert filtered == ["https://example.com/a", "https://example.com/b"]
