"""Tests for pluggable cookie consent providers."""

from __future__ import annotations

from services.quick_scan.cookies import CONSENT_PROVIDERS, SelectorConsentProvider


class TestConsentProviders:
    def test_registry_includes_named_providers(self):
        names = {p.name for p in CONSENT_PROVIDERS}
        assert "onetrust" in names
        assert "cookiebot" in names
        assert "generic" in names

    def test_provider_has_selectors(self):
        for provider in CONSENT_PROVIDERS:
            assert isinstance(provider, SelectorConsentProvider)
            assert len(provider.selectors) > 0
