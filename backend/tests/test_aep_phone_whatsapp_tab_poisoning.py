"""Click Interactions → Click to phone / Click to WhatsApp: exit-link clicks poison their tab.

Live-found on the interactions bench (2026-07-12): an external-protocol / exit-link click
(``tel:``, ``wa.me`` with ``target=_blank``) is handed to an external protocol handler, and every
LATER exit-link click on that SAME page emits no beacon at all — the first click's beacon fires,
the next silently does not. Reloading the tab does not clear it; only a fresh tab does. Both
false-FAIL directions were observed: WhatsApp missed after a phone click, and phone missed after
an earlier probe in the sweep had already clicked an exit link. ``run_phone_whatsapp_probes``
therefore probes phone and WhatsApp each on their OWN clean tab.
"""

import asyncio
from typing import Any, Dict, List

from core.interaction.probes import phone_whatsapp_probe


class _FakePage:
    def __init__(self, context: "_FakeContext", url: str = "https://site.example/contact") -> None:
        self.context = context
        self.url = url
        self.closed = False
        self.goto_calls: List[str] = []

    async def goto(self, url: str, **_kwargs: Any) -> None:
        self.goto_calls.append(url)

    async def wait_for_timeout(self, _ms: int) -> None:
        return None

    async def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self) -> None:
        self.pages: List[_FakePage] = []

    async def new_page(self) -> _FakePage:
        page = _FakePage(self)
        self.pages.append(page)
        return page


def _run(monkeypatch, *, run_phone: bool) -> Dict[str, Any]:
    context = _FakeContext()
    probed_page = _FakePage(context)
    seen: Dict[str, Any] = {}

    async def fake_phone_dom(page, **_kwargs):
        seen["phone_page"] = page
        return [{"interaction_filter_key": "click_phone", "status": "PASS"}]

    async def fake_whatsapp_dom(page, **_kwargs):
        seen["whatsapp_page"] = page
        return [{"interaction_filter_key": "click_whatsapp", "status": "PASS"}]

    monkeypatch.setattr(phone_whatsapp_probe, "_probe_phone_from_dom", fake_phone_dom)
    monkeypatch.setattr(phone_whatsapp_probe, "_probe_whatsapp_from_dom", fake_whatsapp_dom)

    scenarios = asyncio.run(
        phone_whatsapp_probe.run_phone_whatsapp_probes(
            probed_page, run_phone=run_phone, platform="aep_websdk"
        )
    )
    seen["scenarios"] = scenarios
    seen["context"] = context
    seen["probed_page"] = probed_page
    return seen


def test_phone_and_whatsapp_each_get_their_own_clean_tab(monkeypatch):
    seen = _run(monkeypatch, run_phone=True)
    phone_page, whatsapp_page = seen["phone_page"], seen["whatsapp_page"]
    probed = seen["probed_page"]
    assert phone_page is not probed, "phone must not reuse a possibly-poisoned tab"
    assert whatsapp_page is not probed, "WhatsApp must not reuse the tel:-poisoned tab"
    assert phone_page is not whatsapp_page, "each exit-link probe needs its own clean tab"
    for scratch in (phone_page, whatsapp_page):
        assert scratch.goto_calls == [probed.url]
        assert scratch.closed is True, "scratch pages must be cleaned up"
    keys = {s["interaction_filter_key"] for s in seen["scenarios"]}
    assert keys == {"click_phone", "click_whatsapp"}


def test_whatsapp_gets_clean_tab_even_without_phone(monkeypatch):
    """The shared page may already be poisoned by an earlier probe's exit-link click, so the
    WhatsApp probe takes a clean tab regardless of whether the phone probe ran (live-observed:
    click_phone itself was missed this way during a full-sweep run)."""
    seen = _run(monkeypatch, run_phone=False)
    scratch = seen["whatsapp_page"]
    assert scratch is not seen["probed_page"]
    assert scratch.closed is True
    assert "phone_page" not in seen
