"""Phase 6 — CMP detection and structured consent results."""

from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

from core.audit.cdp_slice.runtime import (
    CONSENT_SELECTORS,
    HISTORY_HOOK,
    apply_consent,
    detect_cmp,
    drain_route_changes,
    empty_consent_result,
)


class _ScriptTab:
    """Minimal tab double: routes evaluate() by script content."""

    def __init__(self, responses: Dict[str, Any] | None = None):
        self.responses = responses or {}
        self.calls: List[str] = []
        self._route_changes: List[dict] = []

    async def evaluate(self, script: str) -> Any:
        text = str(script or "")
        self.calls.append(text[:120])
        if "VENDORS" in text and "ACCEPT_SELECTORS" in text:
            return self.responses.get("detect", json.dumps(empty_consent_result()))
        if "tryClick" in text or (text.strip().startswith("((") and "querySelector" in text):
            return self.responses.get("click", "")
        if "getComputedStyle" in text:
            return self.responses.get("banner_visible", False)
        if "__cdpAuditRouteChanges" in text and "JSON.stringify" in text:
            return json.dumps(self._route_changes)
        if "__cdpAuditRouteChanges = []" in text:
            self._route_changes = []
            return True
        if "HistoryPatched" in text or "pushState" in text:
            return True
        return self.responses.get("default")


@pytest.mark.asyncio
async def test_detect_onetrust_banner():
    tab = _ScriptTab(
        {
            "detect": json.dumps(
                {
                    "cmp_detected": True,
                    "vendor": "OneTrust",
                    "consent_interactable": True,
                    "accept_selector": "#onetrust-accept-btn-handler",
                    "frame": "top",
                    "banner_visible": True,
                }
            )
        }
    )
    info = await detect_cmp(tab)
    assert info["cmp_detected"] is True
    assert info["vendor"] == "OneTrust"
    assert info["consent_interactable"] is True
    assert info["accept_selector"] == "#onetrust-accept-btn-handler"


@pytest.mark.asyncio
async def test_detect_cookiebot_global():
    tab = _ScriptTab(
        {
            "detect": json.dumps(
                {
                    "cmp_detected": True,
                    "vendor": "Cookiebot",
                    "consent_interactable": True,
                    "accept_selector": "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
                    "frame": "top",
                    "banner_visible": True,
                }
            )
        }
    )
    info = await detect_cmp(tab)
    assert info["vendor"] == "Cookiebot"
    assert "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll" in CONSENT_SELECTORS or info[
        "accept_selector"
    ]


@pytest.mark.asyncio
async def test_cmp_in_iframe_detected():
    tab = _ScriptTab(
        {
            "detect": json.dumps(
                {
                    "cmp_detected": True,
                    "vendor": "OneTrust",
                    "consent_interactable": True,
                    "accept_selector": "#onetrust-accept-btn-handler",
                    "frame": "iframe:0",
                    "banner_visible": True,
                }
            )
        }
    )
    info = await detect_cmp(tab)
    assert info["frame"].startswith("iframe")
    assert info["consent_interactable"] is True


@pytest.mark.asyncio
async def test_consent_result_structured():
    tab = _ScriptTab(
        {
            "detect": json.dumps(
                {
                    "cmp_detected": True,
                    "vendor": "OneTrust",
                    "consent_interactable": True,
                    "accept_selector": "#cmp-accept",
                    "frame": "top",
                    "banner_visible": True,
                }
            ),
            "click": "top",
            "banner_visible": False,
        }
    )
    result = await apply_consent(tab, dismiss_timeout_s=0.2)
    assert result["cmp_detected"] is True
    assert result["accepted"] is True
    assert result["vendor"] == "OneTrust"
    assert "recollected" in result
    assert result["accepted"] is True

    skipped = await apply_consent(tab, skip_accept=True, dismiss_timeout_s=0.1)
    assert skipped["cmp_detected"] is True
    assert skipped["accepted"] is False


@pytest.mark.asyncio
async def test_consent_not_interactable_returns_accepted_false():
    tab = _ScriptTab(
        {
            "detect": json.dumps(
                {
                    "cmp_detected": True,
                    "vendor": "OneTrust",
                    "consent_interactable": False,
                    "accept_selector": "",
                    "frame": "top",
                    "blocked_reason": "cross_origin_or_opaque",
                }
            )
        }
    )
    result = await apply_consent(tab)
    assert result["cmp_detected"] is True
    assert result["accepted"] is False
    assert result.get("blocked_reason")


@pytest.mark.asyncio
async def test_drain_route_changes():
    tab = _ScriptTab()
    tab._route_changes = [
        {"type": "pushState", "path": "/products", "href": "https://ex/products", "t": 1}
    ]
    routes = await drain_route_changes(tab)
    assert len(routes) == 1
    assert routes[0]["type"] == "pushState"
    assert "pushState" in HISTORY_HOOK
