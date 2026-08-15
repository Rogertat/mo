"""Tests for pluggable cookie consent providers."""

from __future__ import annotations

import pytest

from core.quick_scan import cookies
from core.quick_scan.cookies import CONSENT_PROVIDERS, SelectorConsentProvider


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

    @pytest.mark.asyncio
    async def test_handle_cookies_polls_for_late_banner(self, monkeypatch):
        class FakeButton:
            def __init__(self):
                self.visibility_checks = 0
                self.clicked = False

            async def is_visible(self, timeout=0):
                self.visibility_checks += 1
                return self.visibility_checks >= 2

            async def click(self, timeout=0):
                self.clicked = True

        class FakeLocator:
            def __init__(self, button):
                self.first = button

        class FakePage:
            def __init__(self, button):
                self.button = button

            def locator(self, _selector):
                return FakeLocator(self.button)

        async def no_sleep(_seconds):
            return None

        button = FakeButton()
        monkeypatch.setattr(
            cookies,
            "CONSENT_PROVIDERS",
            [SelectorConsentProvider("late-cmp", ["#accept"])],
        )
        monkeypatch.setattr(cookies, "MAX_COOKIE_SELECTORS", 1)
        monkeypatch.setattr(cookies, "COOKIE_BANNER_WAIT_TIMEOUT_MS", 100)
        monkeypatch.setattr(cookies.asyncio, "sleep", no_sleep)

        accepted = await cookies.handle_cookies(FakePage(button))

        assert accepted is True
        assert button.clicked is True
        assert button.visibility_checks >= 2

    @pytest.mark.asyncio
    async def test_handle_cookies_returns_false_when_no_banner(self, monkeypatch):
        class MissingButton:
            async def is_visible(self, timeout=0):
                return False

        class FakeLocator:
            first = MissingButton()

        class FakePage:
            def locator(self, _selector):
                return FakeLocator()

        monkeypatch.setattr(
            cookies,
            "CONSENT_PROVIDERS",
            [SelectorConsentProvider("missing-cmp", ["#accept"])],
        )
        monkeypatch.setattr(cookies, "MAX_COOKIE_SELECTORS", 1)
        monkeypatch.setattr(cookies, "COOKIE_BANNER_WAIT_TIMEOUT_MS", 0)

        assert await cookies.handle_cookies(FakePage()) is False
