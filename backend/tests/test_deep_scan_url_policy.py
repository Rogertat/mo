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


def test_pagination_query_stripping():
    policy = DEFAULT_URL_POLICY
    assert (
        policy.normalize("https://example.com/blog?page=2&id=9")
        == "https://example.com/blog?id=9"
    )
    assert (
        policy.normalize("https://example.com/list?p=3&offset=20&sort=asc")
        == "https://example.com/list?sort=asc"
    )
    # Pagination variants collapse for dedupe.
    filtered = policy.filter_urls(
        [
            "https://example.com/blog?page=1",
            "https://example.com/blog?page=2",
            "https://example.com/blog?offset=10",
        ],
        entry_url="https://example.com/",
    )
    assert filtered == ["https://example.com/blog"]


def test_pagination_stripping_preserves_allowlist():
    """Pagination strip runs before allowlist; allowlisted non-pagination keys kept."""
    policy = UrlPolicy(query_allowlist=frozenset({"id", "sort", "page"}))
    # page is pagination → stripped even though listed in allowlist;
    # remaining allowlisted keys survive; noise is dropped by allowlist.
    assert (
        policy.normalize("https://example.com/x?page=2&id=5&sort=asc&noise=1")
        == "https://example.com/x?id=5&sort=asc"
    )


def test_locale_prefix_stripping_when_enabled():
    policy = UrlPolicy(strip_locale_prefixes=True)
    assert policy.normalize("https://example.com/en/about") == "https://example.com/about"
    assert policy.normalize("https://example.com/fr/about/") == "https://example.com/about"
    assert policy.normalize("https://example.com/en/") == "https://example.com/"
    # Non-locale first segment preserved.
    assert (
        policy.normalize("https://example.com/products/en")
        == "https://example.com/products/en"
    )
    filtered = policy.filter_urls(
        [
            "https://example.com/en/products",
            "https://example.com/fr/products",
            "https://example.com/de/products?utm_source=x",
        ],
        entry_url="https://example.com/",
    )
    assert filtered == ["https://example.com/products"]


def test_locale_prefix_disabled_by_default():
    assert (
        DEFAULT_URL_POLICY.normalize("https://example.com/en/about")
        == "https://example.com/en/about"
    )
