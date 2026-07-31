"""Unit tests for Tag Scan discovery and artifact fetching."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from core.audit.tag_scan.artifact_fetcher import fetch_discovered_artifacts
from core.audit.tag_scan.container_discovery import (
    _discover_from_html,
    discover_deployments,
)
from core.audit.tag_scan.schemas import DiscoveredArtifact, DiscoveryResult


SAMPLE_LAUNCH_HTML = """
<!doctype html>
<html>
<head>
  <script src="https://assets.adobedtm.com/launch-ABC123456-development.min.js" async></script>
</head>
<body>Launch page</body>
</html>
"""

SAMPLE_GTM_HTML = """
<!doctype html>
<html>
<head>
  <script src="https://www.googletagmanager.com/gtm.js?id=GTM-ABCD123"></script>
</head>
<body></body>
</html>
"""

SAMPLE_ALLOY_HTML = """
<!doctype html>
<html>
<head>
  <script src="https://cdn1.adoberesources.net/alloy/2.19.0/alloy.min.js"></script>
  <script>
    window.alloy = window.alloy || function(){};
    alloy("configure", { datastreamId: "a1b2c3d4-e5f6-7890-abcd-ef1234567890", orgId: "65B229AE5ED637A00A495E96@AdobeOrg" });
  </script>
</head>
<body></body>
</html>
"""

SAMPLE_LAUNCH_AEP_HTML = """
<!doctype html>
<html>
<head>
  <script src="https://assets.adobedtm.com/launch-XYZ999999-production.min.js"></script>
  <script>
    window._satellite = window._satellite || {};
    alloy("configure", { datastreamId: "11111111-2222-3333-4444-555555555555" });
  </script>
</head>
<body></body>
</html>
"""

SAMPLE_GTM_BOOTSTRAP_HTML = """
<!doctype html>
<html>
<head>
  <script>
  (function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
  new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
  j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
  'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
  })(window,document,'script','dataLayer','GTM-MZ98B6J5');</script>
  <script src="https://assets.adobedtm.com/launch-ABC123456-development.min.js" async></script>
</head>
<body></body>
</html>
"""

EMPTY_HTML = "<html><head></head><body>No tags</body></html>"


class TestStaticHtmlDiscovery:
    def test_detects_adobe_launch_from_static_html(self):
        artifacts, signals = _discover_from_html(
            SAMPLE_LAUNCH_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        assert any(a.platform == "adobe_launch" for a in artifacts)
        launch = next(a for a in artifacts if a.platform == "adobe_launch")
        assert "launch-ABC123456-development.min.js" in launch.artifact_url
        assert launch.metadata["library_id"] == "ABC123456"
        assert launch.metadata["environment"] == "development"
        assert launch.discovery_method == "static_html"
        assert signals["satellite_marker"] is False

    def test_detects_gtm_from_static_html(self):
        artifacts, _ = _discover_from_html(
            SAMPLE_GTM_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        gtm = next(a for a in artifacts if a.platform == "gtm")
        assert gtm.metadata["container_id"] == "GTM-ABCD123"
        assert "gtm.js?id=GTM-ABCD123" in gtm.artifact_url

    def test_detects_gtm_from_standard_bootstrap_snippet(self):
        artifacts, _ = _discover_from_html(
            SAMPLE_GTM_BOOTSTRAP_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        assert any(a.platform == "adobe_launch" for a in artifacts)
        gtm = next(a for a in artifacts if a.platform == "gtm")
        assert gtm.metadata["container_id"] == "GTM-MZ98B6J5"
        assert "gtm.js?id=GTM-MZ98B6J5" in gtm.artifact_url

    def test_detects_standalone_alloy_from_static_html(self):
        artifacts, signals = _discover_from_html(
            SAMPLE_ALLOY_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        alloy = next(a for a in artifacts if a.platform == "aep_standalone")
        assert "alloy.min.js" in alloy.artifact_url
        assert signals["datastream_id"] == "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
        assert signals["org_id"] == "65B229AE5ED637A00A495E96@AdobeOrg"
        assert signals["alloy_global_marker"] is True

    def test_detects_launch_hosted_aep_signals(self):
        artifacts, signals = _discover_from_html(
            SAMPLE_LAUNCH_AEP_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        assert any(a.platform == "adobe_launch" for a in artifacts)
        aep = next(a for a in artifacts if a.platform == "aep_launch_hosted")
        assert aep.deployment_pattern in {"launch_hosted", "hybrid"}
        assert aep.metadata["datastream_id"] == "11111111-2222-3333-4444-555555555555"
        assert signals["satellite_marker"] is True

    def test_missing_artifacts_returns_empty_platform_list(self):
        artifacts, signals = _discover_from_html(
            EMPTY_HTML,
            "https://example.com",
            discovery_method="static_html",
        )
        assert artifacts == []
        assert signals["alloy_global_marker"] is False
        assert signals["satellite_marker"] is False


@pytest.mark.asyncio
class TestDiscoverDeployments:
    async def test_static_html_detection_first(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=SAMPLE_LAUNCH_HTML)

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await discover_deployments(
                "https://example.com",
                enable_cdp_fallback=False,
                client=client,
            )

        assert result.discovery_method == "static_html"
        assert result.static_html_available is True
        assert "adobe_launch" in result.platforms_detected
        assert result.cdp_fallback_used is False

    async def test_missing_page_html_skips_cdp_when_disabled(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404, text="not found")

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await discover_deployments(
                "https://example.com",
                enable_cdp_fallback=False,
                client=client,
            )

        assert result.artifacts == []
        assert result.discovery_method == "none"
        assert any("404" in warning for warning in result.warnings)

    async def test_cdp_fallback_used_when_static_html_insufficient(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=EMPTY_HTML)

        cdp_artifact = DiscoveredArtifact(
            platform="gtm",
            deployment_pattern="gtm_container",
            artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-FALLBACK1",
            source_page_url="https://example.com",
            discovery_method="cdp_network",
            status="discovered",
            metadata={"container_id": "GTM-FALLBACK1"},
        )

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with patch(
                "core.audit.tag_scan.container_discovery._discover_via_cdp",
                new=AsyncMock(return_value=([cdp_artifact], [])),
            ) as mock_cdp:
                result = await discover_deployments(
                    "https://example.com",
                    enable_cdp_fallback=True,
                    client=client,
                )

        mock_cdp.assert_awaited_once()
        assert result.cdp_fallback_used is True
        assert result.discovery_method == "static_html+cdp"
        assert any(a.platform == "gtm" for a in result.artifacts)

    async def test_cdp_fallback_skipped_when_static_html_sufficient(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=SAMPLE_GTM_HTML)

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with patch(
                "core.audit.tag_scan.container_discovery._discover_via_cdp",
                new=AsyncMock(return_value=([], [])),
            ) as mock_cdp:
                result = await discover_deployments(
                    "https://example.com",
                    enable_cdp_fallback=True,
                    client=client,
                )

        mock_cdp.assert_not_awaited()
        assert result.cdp_fallback_used is False
        assert any(a.platform == "gtm" for a in result.artifacts)

    async def test_cdp_runs_when_required_gtm_missing_but_launch_present(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, text=SAMPLE_LAUNCH_HTML)

        cdp_artifact = DiscoveredArtifact(
            platform="gtm",
            deployment_pattern="gtm_container",
            artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-REQ1",
            source_page_url="https://example.com",
            discovery_method="cdp_network",
            status="discovered",
            metadata={"container_id": "GTM-REQ1"},
        )

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with patch(
                "core.audit.tag_scan.container_discovery._discover_via_cdp",
                new=AsyncMock(return_value=([cdp_artifact], [])),
            ) as mock_cdp:
                result = await discover_deployments(
                    "https://example.com",
                    enable_cdp_fallback=True,
                    required_platforms={"gtm"},
                    client=client,
                )

        mock_cdp.assert_awaited_once()
        assert result.cdp_fallback_used is True
        assert {a.platform for a in result.artifacts} >= {"adobe_launch", "gtm"}


@pytest.mark.asyncio
class TestArtifactFetcher:
    async def _discovery_with(self, artifact: DiscoveredArtifact) -> DiscoveryResult:
        return DiscoveryResult(
            source_page_url="https://example.com",
            discovery_method="static_html",
            platforms_detected=[artifact.platform],
            artifacts=[artifact],
        )

    async def test_fetch_success(self):
        body = b"window._satellite=window._satellite||{};"

        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                content=body,
                headers={"Content-Type": "application/javascript"},
            )

        artifact = DiscoveredArtifact(
            platform="adobe_launch",
            deployment_pattern="launch_hosted",
            artifact_url="https://assets.adobedtm.com/launch-ABC123456-development.min.js",
            source_page_url="https://example.com",
            discovery_method="static_html",
            status="discovered",
            metadata={"library_id": "ABC123456"},
        )
        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await fetch_discovered_artifacts(
                await self._discovery_with(artifact),
                client=client,
            )

        fetched = result.artifacts[0]
        assert fetched.status == "fetched"
        assert fetched.http_status == 200
        assert fetched.bytes_length == len(body)
        assert fetched.sha256

    async def test_fetch_missing_artifact(self):
        async def _handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404, text="missing")

        artifact = DiscoveredArtifact(
            platform="gtm",
            deployment_pattern="gtm_container",
            artifact_url="https://www.googletagmanager.com/gtm.js?id=GTM-MISSING",
            source_page_url="https://example.com",
            discovery_method="static_html",
            status="discovered",
            metadata={"container_id": "GTM-MISSING"},
        )
        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await fetch_discovered_artifacts(
                await self._discovery_with(artifact),
                client=client,
            )

        assert result.artifacts[0].status == "missing"
        assert result.artifacts[0].http_status == 404

    async def test_signal_only_page_url_is_not_fetched(self):
        artifact = DiscoveredArtifact(
            platform="aep_launch_hosted",
            deployment_pattern="launch_hosted",
            artifact_url="https://example.com",
            source_page_url="https://example.com",
            discovery_method="static_html",
            status="signal_only",
            metadata={"alloy_global_marker": True},
        )
        discovery = await self._discovery_with(artifact)

        async def _handler(request: httpx.Request) -> httpx.Response:
            raise AssertionError("signal-only page URL should not be fetched")

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            result = await fetch_discovered_artifacts(discovery, client=client)

        assert result.artifacts == []


@pytest.mark.asyncio
class TestCdpFallbackSafety:
    async def test_cdp_import_missing_is_safe(self):
        from core.audit.tag_scan.container_discovery import _discover_via_cdp
        import builtins

        real_import = builtins.__import__

        def _fake_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "nodriver":
                raise ImportError("nodriver is not installed")
            return real_import(name, globals, locals, fromlist, level)

        with patch("builtins.__import__", side_effect=_fake_import):
            artifacts, warnings = await _discover_via_cdp(
                "https://example.com",
                timeout=5.0,
            )
        assert artifacts == []
        assert any("nodriver" in warning.lower() for warning in warnings)

    async def test_cdp_runtime_failure_is_safe(self):
        from core.audit.tag_scan.container_discovery import _discover_via_cdp

        mock_module = MagicMock()
        mock_module.start = AsyncMock(side_effect=RuntimeError("browser failed"))
        with patch.dict("sys.modules", {"nodriver": mock_module}):
            artifacts, warnings = await _discover_via_cdp(
                "https://example.com",
                timeout=5.0,
            )
        assert artifacts == []
        assert any("CDP fallback failed" in warning for warning in warnings)
