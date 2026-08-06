"""AEP internal-search auto heal: probe metadata + Web SDK rule settings."""

from __future__ import annotations

import asyncio

from core.heal.aep.plan import build_aep_heal_plan
from core.interaction.probes.internal_search_probe import (
    capture_search_control_metadata,
    run_internal_search_probe,
    try_internal_search_on_locator,
)
from core.platform.aep_websdk.rules import event_settings_for, search_submit_event_source


class _FakeElementHandle:
    def __init__(self, *, input_selector: str, form_selector: str = ""):
        self.input_selector = input_selector
        self.form_selector = form_selector
        self.is_form = bool(form_selector)

    async def evaluate(self, script: str):
        if "aria-label" in script:
            return "Search products"
        if "newsletter" in script:
            return False
        return ""

    async def evaluate_handle(self, script: str):
        if "closest('form')" in script and self.form_selector:
            return _FakeFormHandle(self.form_selector)
        return None


class _FakeFormHandle:
    def __init__(self, selector: str):
        self.selector = selector

    def as_element(self):
        return _FakeElementHandle(input_selector=self.selector, form_selector="")


class _FakeLocator:
    def __init__(self, handle: _FakeElementHandle):
        self._handle = handle

    async def element_handle(self):
        return self._handle


def test_internal_search_types_real_key_events_before_enter():
    calls = []

    class _Page:
        async def wait_for_timeout(self, value):
            calls.append(("wait", value))

    class _SearchLocator:
        async def is_visible(self, **_kwargs):
            return True

        async def scroll_into_view_if_needed(self, **_kwargs):
            calls.append(("scroll", None))

        async def click(self, **_kwargs):
            calls.append(("click", None))

        async def fill(self, value, **_kwargs):
            calls.append(("fill", value))

        async def press_sequentially(self, value, **kwargs):
            calls.append(("type", value, kwargs.get("delay")))

        async def press(self, value, **_kwargs):
            calls.append(("press", value))

    attempted = asyncio.run(
        try_internal_search_on_locator(_Page(), _SearchLocator())
    )

    assert attempted is True
    assert ("fill", "") in calls
    assert ("type", "test", 75) in calls
    assert ("fill", "test") not in calls
    assert calls.index(("type", "test", 75)) < calls.index(("press", "Enter"))


def test_search_metadata_is_heal_ready_for_dedicated_search_form():
    from core.interaction.probes.internal_search_probe import search_metadata_is_heal_ready

    assert search_metadata_is_heal_ready(
        {
            "selector": "#siteSearchForm",
            "submit_selector": "#siteSearchForm",
            "input_selector": "#siteSearchForm input[type='search']",
            "search_trigger": "submit",
        }
    )


def test_search_metadata_is_heal_ready_for_overlay_input_enter():
    from core.interaction.probes.internal_search_probe import search_metadata_is_heal_ready

    assert search_metadata_is_heal_ready(
        {
            "selector": "input[type='search']",
            "input_selector": "input[type='search']",
            "search_trigger": "searchsubmit",
        }
    )


def test_enrich_search_metadata_backfills_cdp_input_selector_only():
    from core.interaction.probes.internal_search_probe import (
        enrich_search_metadata_for_heal,
        search_metadata_is_heal_ready,
    )

    meta = enrich_search_metadata_for_heal(
        {
            "selector": "input[placeholder*='Search' i]",
            "tag": "input",
            "control_label": "Search",
            "engine": "nodriver_cdp",
        }
    )
    assert meta["search_trigger"] == "searchsubmit"
    assert meta["input_selector"] == "input[placeholder*='Search' i]"
    assert search_metadata_is_heal_ready(meta)


def test_enrich_search_metadata_backfills_form_submit_path():
    from core.interaction.probes.internal_search_probe import (
        enrich_search_metadata_for_heal,
        search_metadata_is_heal_ready,
    )

    meta = enrich_search_metadata_for_heal(
        {
            "selector": "#siteSearchForm",
            "tag": "form",
            "control_label": "Site search",
        }
    )
    assert meta["search_trigger"] == "submit"
    assert meta["submit_selector"] == "#siteSearchForm"
    assert search_metadata_is_heal_ready(meta)


def test_enrich_search_metadata_replaces_audit_stamp_with_live_input_selector():
    from core.interaction.probes.internal_search_probe import (
        enrich_search_metadata_for_heal,
        search_metadata_is_heal_ready,
    )

    meta = enrich_search_metadata_for_heal(
        {
            "selector": '[data-cdp-audit-btn="search:1"]',
            "tag": "input",
            "input_type": "search",
            "placeholder": "Search here",
            "control_label": "Search",
            "engine": "nodriver_cdp",
        }
    )
    assert meta["selector"] == 'input[placeholder="Search here"]'
    assert meta["input_selector"] == 'input[placeholder="Search here"]'
    assert meta["selector_source"] == "production_fallback"
    assert search_metadata_is_heal_ready(meta)


def test_search_metadata_rejects_newsletter_scope():
    from core.interaction.probes.internal_search_probe import search_metadata_is_heal_ready

    assert not search_metadata_is_heal_ready(
        {
            "selector": "#newsletterForm",
            "submit_selector": "#newsletterForm",
            "input_selector": "#newsletterForm input[type='email']",
            "search_trigger": "submit",
        }
    )


def test_capture_search_control_metadata_falls_back_to_enter_key_trigger(monkeypatch):
    handle = _FakeElementHandle(input_selector="input[name='q']")

    async def _selector(_element):
        return {"selector": "input[name='q']", "source": "name", "unique": True}

    monkeypatch.setattr(
        "core.interaction.element_selector.build_element_selector",
        _selector,
    )
    meta = asyncio.run(capture_search_control_metadata(_FakeLocator(handle)))

    assert meta["selector"] == "input[name='q']"
    assert meta["search_trigger"] == "searchsubmit"


def test_searchsubmit_event_settings_embed_selector_in_source():
    settings = event_settings_for("searchsubmit", "input[name='q']")
    assert "source" in settings
    assert "input[name='q']" in settings["source"]
    assert settings["source"] == search_submit_event_source("input[name='q']")
    assert "document.addEventListener('keydown'" in settings["source"]
    assert "querySelectorAll" not in settings["source"]


def test_searchsubmit_event_source_uses_delegation_for_dynamic_inputs():
    source = search_submit_event_source("input[type='search']")
    assert "SELECTOR" in source
    assert "isSearchInput" in source
    assert "fireSearch" in source
    assert "document.addEventListener('keydown'" in source
    assert "__aepHealSearchTerm" in source
    assert "searchTerm" in source


def test_search_term_resolver_reads_stamped_term():
    from core.platform.aep_websdk.rules import search_term_resolver_source

    source = search_term_resolver_source()
    assert "__aepHealSearchTerm" in source
    assert "ev.searchTerm" in source
    assert "input[type=\"search\"]" in source


def test_internal_search_recipe_uses_search_term_token():
    from core.heal.aep.plan import AEP_HEAL_RECIPES
    from core.platform.aep_websdk.rules import SEARCH_TERM_TOKEN

    recipe = AEP_HEAL_RECIPES["aep_internal_search_classified"]
    assert recipe["web_interaction_name"] == SEARCH_TERM_TOKEN


def test_run_internal_search_probe_stamps_selector_metadata(monkeypatch):
    class _Page:
        url = "http://localhost:8001/index.html"

        def locator(self, _selector):
            return self

        async def count(self):
            return 1

        async def is_visible(self, **_kwargs):
            return True

        async def scroll_into_view_if_needed(self, **_kwargs):
            return None

        async def click(self, **_kwargs):
            return None

        async def fill(self, *_args, **_kwargs):
            return None

        async def press(self, *_args, **_kwargs):
            return None

        def on(self, *_args, **_kwargs):
            return None

        def remove_listener(self, *_args, **_kwargs):
            return None

        async def wait_for_timeout(self, *_args, **_kwargs):
            return None

    async def _fake_find(*_args, **_kwargs):
        return True, object()

    async def _fake_capture(_locator):
        return {
            "selector": "#searchForm",
            "submit_selector": "#searchForm",
            "input_selector": "#searchForm input",
            "control_label": "Site search",
            "search_trigger": "submit",
            "interaction_kind": "search",
        }

    async def _fake_count(page, action):
        await action()
        return 0

    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.find_and_try_internal_search",
        _fake_find,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.capture_search_control_metadata",
        _fake_capture,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.count_aep_search_hits_during",
        _fake_count,
    )

    scenarios = asyncio.run(
        run_internal_search_probe(_Page(), audit_type="aep_websdk")
    )
    assert len(scenarios) == 1
    meta = scenarios[0]["element_metadata"]
    assert meta["selector"] == "#searchForm"
    assert meta["search_trigger"] == "submit"
    assert scenarios[0]["interaction_filter_key"] == "search"

    plan = build_aep_heal_plan(
        {},
        {"scenario_ids": ["internal_search_tracking"], "heal_rows": scenarios},
    )
    assert plan["fixes"][0]["trigger"] == "submit"
    assert plan["fixes"][0]["element_selector"] == "#searchForm"


def test_prescriptive_search_submits_once_inside_capture_window(monkeypatch):
    locator = object()
    attempts = []

    async def _resolve(*_args, **_kwargs):
        return locator

    async def _try(_page, resolved):
        attempts.append(resolved)
        return True

    async def _capture(_locator):
        return {
            "selector": "#siteSearch",
            "input_selector": "#siteSearch",
            "control_label": "Site search",
            "search_trigger": "searchsubmit",
        }

    async def _evaluate(_page, action, **_kwargs):
        await action()
        return {
            "scenario_id": "internal_search_tracking",
            "status": "FAIL",
            "element_metadata": {},
        }

    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.resolve_visible_search_locator",
        _resolve,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe._resolve_search_locator",
        _resolve,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.try_internal_search_on_locator",
        _try,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.capture_search_control_metadata",
        _capture,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe.evaluate_probe_interaction",
        _evaluate,
    )
    monkeypatch.setattr(
        "core.interaction.element_selector.stamp_live_selector_on_element",
        _capture,
    )

    rows = asyncio.run(
        run_internal_search_probe(
            object(),
            audit_type="launch",
            prescriptive_mode=True,
            platform="adobe_launch",
        )
    )

    assert len(rows) == 1
    assert attempts == [locator]


def test_capture_search_control_metadata_rejects_newsletter_form(monkeypatch):
    handle = _FakeElementHandle(
        input_selector="#newsletterForm input[type='email']",
        form_selector="#newsletterForm",
    )

    async def _selector(element):
        if "email" in element.input_selector:
            return {"selector": "#newsletterForm input[type='email']", "source": "type", "unique": True}
        return {"selector": "#newsletterForm", "source": "id", "unique": True}

    async def _newsletter(_form_handle):
        return True

    async def _closest(_handle):
        return _FakeElementHandle(input_selector="#newsletterForm", form_selector="")

    monkeypatch.setattr("core.interaction.element_selector.build_element_selector", _selector)
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe._closest_form_handle",
        _closest,
    )
    monkeypatch.setattr(
        "core.interaction.probes.internal_search_probe._form_is_newsletter",
        _newsletter,
    )
    meta = asyncio.run(capture_search_control_metadata(_FakeLocator(handle)))

    assert meta["selector"] == "#newsletterForm input[type='email']"
    assert meta["search_trigger"] == "searchsubmit"
    assert "submit_selector" not in meta


def test_search_heal_skips_without_scoped_metadata():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["internal_search_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "internal_search_tracking",
                    "interaction_filter_key": "search",
                    "element_metadata": {"control_label": "Site search"},
                }
            ],
        },
    )
    assert plan["fixes"] == []
    assert plan["skipped_scenarios"] == ["internal_search_tracking"]


def test_search_heal_skips_newsletter_form_scope():
    plan = build_aep_heal_plan(
        {},
        {
            "scenario_ids": ["internal_search_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "internal_search_tracking",
                    "element_metadata": {
                        "selector": "#newsletterForm",
                        "submit_selector": "#newsletterForm",
                        "input_selector": "#newsletterForm input[type='email']",
                        "search_trigger": "submit",
                    },
                }
            ],
        },
    )
    assert plan["fixes"] == []
    assert "internal_search_tracking" in plan["skipped_scenarios"]
