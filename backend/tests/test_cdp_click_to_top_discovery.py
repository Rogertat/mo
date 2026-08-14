"""CDP click_to_top discovery must find .back-to-top even when scroll-hidden."""

import pytest

from core.audit.cdp_slice import runner
from core.audit.cdp_slice.aep_catalog import aep_specs_by_key
from core.interaction.discovery.classifier import classify_interaction
from core.platform.ids import PLATFORM_LAUNCH


def test_click_to_top_catalog_selector_matches_back_to_top_button():
    spec = aep_specs_by_key()["click_to_top"]
    assert "button.back-to-top" in spec.selector or ".back-to-top" in spec.selector
    assert "Back to top" in spec.selector or "back-to-top" in spec.selector.lower()
    # Prefer click_to_top before button_click so the control is not swallowed.
    keys = [s.key for s in __import__("core.audit.cdp_slice.aep_catalog", fromlist=["AEP_INTERACTION_SPECS"]).AEP_INTERACTION_SPECS]
    assert keys.index("click_to_top") < keys.index("button_click")


def test_classify_back_to_top_button_as_click_to_top():
    key, confidence, _ = classify_interaction(
        {
            "tag": "button",
            "text": "Back to top",
            "aria_label": "Back to top",
            "class_name": "back-to-top",
            "href": "",
            "input_type": "button",
        }
    )
    assert key == "click_to_top"
    assert confidence >= 0.9


@pytest.mark.asyncio
async def test_catalog_slice_scrolls_before_click_to_top_discovery(monkeypatch):
    prepare_calls: list[str] = []
    discover_calls: list[dict] = []
    warm_calls = {"n": 0}

    async def fake_warm(_tab) -> None:
        warm_calls["n"] += 1

    async def fake_prepare(_tab, key: str) -> None:
        prepare_calls.append(key)

    async def fake_discover(_tab, *, css_selector=None, prefix=None, max_items=0, require_visible=True):
        discover_calls.append(
            {
                "prefix": prefix,
                "require_visible": require_visible,
                "selector": css_selector,
            }
        )
        if prefix == "click_to_top" and require_visible is False:
            return [
                {
                    "selector": "[data-cdp-audit-btn='click_to_top:1']",
                    "text": "Back to top",
                    "aria_label": "Back to top",
                    "heading": "Back to top",
                    "tag": "button",
                    "class_name": "back-to-top",
                    "href": "",
                    "index": 1,
                }
            ]
        return []

    async def fake_perform(*_a, **_k):
        return True

    async def fake_wait(*_a, **_k):
        return None

    async def fake_drain(*_a, **_k):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_warm)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_prepare)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover)
    monkeypatch.setattr(runner, "_perform_action", fake_perform)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain)
    monkeypatch.setattr(runner, "_catalog_specs_for_platform", lambda *_a, **_k: [
        type(
            "S",
            (),
            {
                "key": "click_to_top",
                "label": "Click to top",
                "category": "Click Interactions",
                "action": "click_to_top",
                "selector": ".back-to-top, button.back-to-top, [aria-label*='Back to top' i]",
            },
        )()
    ])
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    bucket = [{"platform": "launch", "url": "after", "body": "pe=lnk_o"}]
    rows = await runner._run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"click_to_top"},
        platform=PLATFORM_LAUNCH,
    )

    assert warm_calls["n"] == 1
    assert prepare_calls == ["click_to_top"]
    assert any(c["require_visible"] is False for c in discover_calls)
    assert len(rows) == 1
    assert rows[0]["interaction_filter_key"] == "click_to_top"
    assert rows[0]["status"] != "INFO"


@pytest.mark.asyncio
async def test_deferred_control_from_button_click_is_exercised_as_click_to_top(monkeypatch):
    """Broad button discover must not drop a back-to-top that belongs to click_to_top."""

    async def fake_warm(_tab) -> None:
        return None

    async def fake_prepare(_tab, _key: str) -> None:
        return None

    async def fake_discover(_tab, *, css_selector=None, prefix=None, max_items=0, require_visible=True):
        if prefix == "click_to_top":
            return []
        if prefix == "button_click":
            return [
                {
                    "selector": "[data-cdp-audit-btn='button_click:1']",
                    "text": "Back to top",
                    "aria_label": "Back to top",
                    "heading": "Back to top",
                    "tag": "button",
                    "class_name": "back-to-top",
                    "href": "",
                    "index": 1,
                }
            ]
        return []

    async def fake_perform(*_a, **_k):
        return True

    async def fake_wait(*_a, **_k):
        return None

    async def fake_drain(*_a, **_k):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_warm)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_prepare)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover)
    monkeypatch.setattr(runner, "_perform_action", fake_perform)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain)
    monkeypatch.setattr(
        runner,
        "_catalog_specs_for_platform",
        lambda *_a, **_k: [
            type(
                "S",
                (),
                {
                    "key": "click_to_top",
                    "label": "Click to top",
                    "category": "Click Interactions",
                    "action": "click_to_top",
                    "selector": ".back-to-top",
                },
            )(),
            type(
                "S",
                (),
                {
                    "key": "button_click",
                    "label": "Button click",
                    "category": "Click Interactions",
                    "action": "click",
                    "selector": "button",
                },
            )(),
        ],
    )
    monkeypatch.setattr(
        runner,
        "_canonical_filter_key_for_control",
        lambda key, control: (
            "click_to_top"
            if "back-to-top" in str(control.get("class_name") or "")
            else key
        ),
    )

    bucket = [{"platform": "launch", "url": "after", "body": "pe=lnk_o"}]
    rows = await runner._run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"click_to_top", "button_click"},
        platform=PLATFORM_LAUNCH,
    )

    click_to_top_rows = [r for r in rows if r["interaction_filter_key"] == "click_to_top"]
    assert click_to_top_rows
    assert all(r["status"] != "INFO" for r in click_to_top_rows)
    assert any("Back to top" in str(r.get("scenario_title") or "") for r in click_to_top_rows)


@pytest.mark.asyncio
async def test_same_back_to_top_cta_is_not_emitted_twice(monkeypatch):
    """One physical Back to top control → execute once, fan-out mapped scenarios."""

    async def fake_warm(_tab) -> None:
        return None

    async def fake_prepare(_tab, _key: str) -> None:
        return None

    async def fake_discover(_tab, *, css_selector=None, prefix=None, max_items=0, require_visible=True):
        if prefix == "click_to_top":
            return [
                {
                    "selector": "[data-cdp-audit-btn='click_to_top:1']",
                    "text": "Back to top",
                    "aria_label": "Back to top",
                    "heading": "Back to top",
                    "tag": "button",
                    "class_name": "back-to-top",
                    "href": "",
                    "index": 1,
                    "audit_uid": "u-back-top",
                }
            ]
        if prefix == "button_click":
            # Same CTA rediscovered under a broad button selector with volatile fields.
            return [
                {
                    "selector": "[data-cdp-audit-btn='button_click:1']",
                    "text": "Back to top",
                    "aria_label": "Back to top",
                    "heading": "Footer",
                    "tag": "button",
                    "class_name": "back-to-top visible",
                    "href": "",
                    "index": 1,
                    "placement_id": "footer",
                    "audit_uid": "u-back-top",
                }
            ]
        return []

    perform_calls = {"n": 0}

    async def fake_perform(*_a, **_k):
        perform_calls["n"] += 1
        # First click succeeds; a second attempt would fail (button hides after scroll-top).
        return perform_calls["n"] == 1

    async def fake_wait(*_a, **_k):
        return None

    async def fake_drain(*_a, **_k):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_warm)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_prepare)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover)
    monkeypatch.setattr(runner, "_perform_action", fake_perform)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain)
    monkeypatch.setattr(
        runner,
        "_catalog_specs_for_platform",
        lambda *_a, **_k: [
            type(
                "S",
                (),
                {
                    "key": "click_to_top",
                    "label": "Click to top",
                    "category": "Click Interactions",
                    "action": "click_to_top",
                    "selector": ".back-to-top",
                },
            )(),
            type(
                "S",
                (),
                {
                    "key": "button_click",
                    "label": "Button click",
                    "category": "Click Interactions",
                    "action": "click",
                    "selector": "button",
                },
            )(),
        ],
    )
    monkeypatch.setattr(
        runner,
        "_canonical_filter_key_for_control",
        lambda key, control: (
            "click_to_top"
            if "back-to-top" in str(control.get("class_name") or "")
            else key
        ),
    )

    bucket = [{"platform": "aep_websdk", "url": "edge", "body": "{}"}]
    rows = await runner._run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"click_to_top", "button_click"},
        platform="aep_websdk",
    )

    click_to_top_rows = [r for r in rows if r["interaction_filter_key"] == "click_to_top"]
    button_rows = [r for r in rows if r["interaction_filter_key"] == "button_click"]
    assert len(click_to_top_rows) == 1
    assert len(button_rows) == 1
    assert perform_calls["n"] == 1
    assert "Could not exercise" not in str(click_to_top_rows[0].get("details") or "")
    meta = button_rows[0].get("element_metadata") or {}
    assert meta.get("shared_execution") is True
    assert meta.get("executed_as_filter_key") == "click_to_top"
    assert "button_click" in (meta.get("mapped_interaction_keys") or [])
    assert "shared execution via click_to_top" in str(button_rows[0].get("details") or "")


@pytest.mark.asyncio
async def test_duplicate_discovered_same_cta_collapsed_to_one_row(monkeypatch):
    """Discover returning the same CTA twice must still emit a single scenario."""

    async def fake_warm(_tab) -> None:
        return None

    async def fake_prepare(_tab, _key: str) -> None:
        return None

    async def fake_discover(_tab, *, css_selector=None, prefix=None, max_items=0, require_visible=True):
        if prefix != "click_to_top":
            return []
        return [
            {
                "selector": "[data-cdp-audit-btn='click_to_top:1']",
                "text": "Back to top",
                "aria_label": "Back to top",
                "heading": "Back to top",
                "tag": "button",
                "class_name": "back-to-top wrap",
                "href": "",
                "index": 1,
                "audit_uid": "u-same",
            },
            {
                "selector": "[data-cdp-audit-btn='click_to_top:2']",
                "text": "Back to top",
                "aria_label": "Back to top",
                "heading": "Back to top",
                "tag": "button",
                "class_name": "back-to-top",
                "href": "",
                "index": 2,
                "audit_uid": "u-same",
            },
        ]

    async def fake_perform(*_a, **_k):
        return True

    async def fake_wait(*_a, **_k):
        return None

    async def fake_drain(*_a, **_k):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_warm)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_prepare)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover)
    monkeypatch.setattr(runner, "_perform_action", fake_perform)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_drain)
    monkeypatch.setattr(
        runner,
        "_catalog_specs_for_platform",
        lambda *_a, **_k: [
            type(
                "S",
                (),
                {
                    "key": "click_to_top",
                    "label": "Click to top",
                    "category": "Click Interactions",
                    "action": "click_to_top",
                    "selector": ".back-to-top",
                },
            )()
        ],
    )
    monkeypatch.setattr(runner, "_canonical_filter_key_for_control", lambda key, _c: key)

    bucket = [{"platform": "launch", "url": "after", "body": "pe=lnk_o"}]
    rows = await runner._run_catalog_slice(
        object(),
        bucket,
        "https://example.com",
        {"click_to_top"},
        platform=PLATFORM_LAUNCH,
    )

    click_to_top_rows = [r for r in rows if r["interaction_filter_key"] == "click_to_top"]
    assert len(click_to_top_rows) == 1
