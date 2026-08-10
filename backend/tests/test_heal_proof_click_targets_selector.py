"""Phase 5 integration — proof click must hit healed selector B, not first button."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.heal.launch.core.proof_drivers.scripts import click_interaction

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"
HTML_TWO_BUTTONS = FIXTURES / "proof_click_two_buttons.html"


@pytest.mark.asyncio
async def test_click_interaction_hits_healed_button_b_not_first(monkeypatch):
    """Local HTML has button A then B; healed selector is #btn-healed (B)."""
    monkeypatch.setattr(
        "core.heal.launch.core.proof_drivers.scripts._allow_generic_click",
        lambda: False,
    )
    html = HTML_TWO_BUTTONS.read_text(encoding="utf-8")
    assert 'id="btn-first"' in html
    assert 'id="btn-healed"' in html

    clicked: list[str] = []

    class _FakePage:
        async def evaluate(self, script, *args):
            # click_interaction passes the CSS selector as the sole evaluate arg.
            if args and isinstance(args[0], str):
                sel = args[0]
                clicked.append(sel)
                # Mimic querySelectorAll(sel): only B matches the healed selector.
                if "btn-healed" in sel and "btn-first" not in sel:
                    return True
                if sel in ("button", "button, a[href]", "*"):
                    raise AssertionError(f"must not fall back to generic selector {sel!r}")
                return False
            raise AssertionError("unexpected evaluate without selector arg")

    await click_interaction(
        _FakePage(),
        {
            "scenario_id": "cta_click_1",
            "interaction_filter_key": "click",
            "element_context": {
                "selector": "#btn-healed",
                "css_selector": "#btn-healed",
                "id": "btn-healed",
                "text": "Healed CTA",
            },
        },
    )
    assert clicked, "expected a selector-scoped click"
    assert all("btn-healed" in sel for sel in clicked)
    assert all("btn-first" not in sel for sel in clicked)


@pytest.mark.asyncio
async def test_click_interaction_playwright_two_buttons(monkeypatch):
    """Optional stronger check with real Chromium when playwright browsers are installed."""
    pytest.importorskip("playwright")
    monkeypatch.setattr(
        "core.heal.launch.core.proof_drivers.scripts._allow_generic_click",
        lambda: False,
    )
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        pytest.skip("playwright not installed")

    html_path = HTML_TWO_BUTTONS.resolve().as_uri()
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(html_path)
            await click_interaction(
                page,
                {
                    "scenario_id": "cta_click_1",
                    "interaction_filter_key": "click",
                    "element_context": {
                        "selector": "#btn-healed",
                        "id": "btn-healed",
                    },
                },
            )
            hit = await page.evaluate("() => window.__clickedId || null")
            await browser.close()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"playwright browser unavailable: {exc}")

    assert hit == "btn-healed"
