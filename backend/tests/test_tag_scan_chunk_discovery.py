"""Unit tests for Tag Scan referenced-chunk URL discovery."""

from __future__ import annotations

from core.audit.tag_scan.chunk_discovery import (
    DEFAULT_MAX_REFERENCED_CHUNKS,
    discover_referenced_chunks,
    extract_script_urls_from_body,
    is_http_script_url,
)
from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
)

SOURCE_PAGE = "https://example.com/home"
PARENT_URL = "https://cdn.example.com/loader.js"


def _fetch_with_body(body: str, *, url: str = PARENT_URL, platform: str = "gtm") -> FetchResult:
    return FetchResult(
        artifacts=[
            FetchedArtifact(
                url=url,
                status="fetched",
                platform=platform,
                body=body,
            )
        ]
    )


def _discovery() -> DiscoveryResult:
    return DiscoveryResult(
        source_page_url=SOURCE_PAGE,
        discovery_method="static_html",
        platforms_detected=["gtm"],
        artifacts=[
            DiscoveredArtifact(
                platform="gtm",
                deployment_pattern="gtm_container",
                artifact_url=PARENT_URL,
                source_page_url=SOURCE_PAGE,
                discovery_method="static_html",
            )
        ],
        static_html_available=True,
    )


class TestChunkDiscovery:
    def test_extracts_gtm_and_gtag_urls(self):
        body = (
            'j.src="https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123";'
            'gtag.src="https://www.googletagmanager.com/gtag/js?id=G-ABC123";'
        )
        result = discover_referenced_chunks(_discovery(), _fetch_with_body(body))
        urls = {item.artifact_url for item in result}
        assert "https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123" in urls
        assert "https://www.googletagmanager.com/gtag/js?id=G-ABC123" in urls
        assert all(item.platform == "gtm" for item in result)
        assert all(item.metadata.get("referenced_chunk") is True for item in result)

    def test_extracts_launch_and_dtm_urls(self):
        body = (
            'src="https://assets.adobedtm.com/launch-ABC123-production.min.js";'
            'lib="https://assets.adobedtm.com/satelliteLib-DEADBEEF.js";'
        )
        fetch = _fetch_with_body(body, platform="adobe_launch")
        result = discover_referenced_chunks(_discovery(), fetch)
        urls = {item.artifact_url for item in result}
        assert "https://assets.adobedtm.com/launch-ABC123-production.min.js" in urls
        assert "https://assets.adobedtm.com/satelliteLib-DEADBEEF.js" in urls

    def test_resolves_same_origin_relative_js(self):
        body = 'script.src="/chunks/container.js";'
        urls = extract_script_urls_from_body(body, parent_url=PARENT_URL)
        assert "https://cdn.example.com/chunks/container.js" in urls

    def test_skips_non_http_schemes(self):
        body = (
            'a="javascript:void(0)";'
            'b="ftp://files.example.com/lib.js";'
            'c="https://www.googletagmanager.com/gtm.js?id=GTM-OK";'
        )
        result = discover_referenced_chunks(_discovery(), _fetch_with_body(body))
        urls = {item.artifact_url for item in result}
        assert "https://www.googletagmanager.com/gtm.js?id=GTM-OK" in urls
        assert all(is_http_script_url(url) for url in urls)
        assert not any(url.startswith("ftp:") for url in urls)
        assert not any(url.startswith("javascript:") for url in urls)

    def test_skips_source_page_and_parent_url(self):
        body = (
            f'src="{SOURCE_PAGE}";'
            f'parent="{PARENT_URL}";'
            'ok="https://www.googletagmanager.com/gtm.js?id=GTM-OK";'
        )
        result = discover_referenced_chunks(_discovery(), _fetch_with_body(body))
        urls = {item.artifact_url for item in result}
        assert SOURCE_PAGE not in urls
        assert PARENT_URL not in urls
        assert "https://www.googletagmanager.com/gtm.js?id=GTM-OK" in urls

    def test_dedupes_against_already_fetched(self):
        already = "https://www.googletagmanager.com/gtm.js?id=GTM-ALREADY"
        body = (
            f'src="{already}";'
            'other="https://www.googletagmanager.com/gtm.js?id=GTM-NEW";'
            f'dupe="{already}";'
        )
        fetch = FetchResult(
            artifacts=[
                FetchedArtifact(
                    url=PARENT_URL,
                    status="fetched",
                    platform="gtm",
                    body=body,
                ),
                FetchedArtifact(
                    url=already,
                    status="fetched",
                    platform="gtm",
                    body="/* already */",
                ),
            ]
        )
        result = discover_referenced_chunks(_discovery(), fetch)
        urls = [item.artifact_url for item in result]
        assert urls.count(already) == 0
        assert urls.count("https://www.googletagmanager.com/gtm.js?id=GTM-NEW") == 1

    def test_caps_new_urls(self):
        scripts = [
            f'https://cdn.example.com/chunk-{index}.js'
            for index in range(DEFAULT_MAX_REFERENCED_CHUNKS + 3)
        ]
        body = ";".join(f'src="{url}"' for url in scripts)
        result = discover_referenced_chunks(_discovery(), _fetch_with_body(body))
        assert len(result) == DEFAULT_MAX_REFERENCED_CHUNKS

    def test_reconstructs_concatenated_gtm_loader(self):
        body = (
            "j.src='https://www.googletagmanager.com/gtm.js?id='+i;"
            "var i='GTM-CONCAT1';"
        )
        result = discover_referenced_chunks(_discovery(), _fetch_with_body(body))
        assert any(
            item.artifact_url == "https://www.googletagmanager.com/gtm.js?id=GTM-CONCAT1"
            for item in result
        )
