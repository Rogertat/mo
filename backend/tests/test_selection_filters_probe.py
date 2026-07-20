"""Filter probe coverage for tab-style filter bars."""

import asyncio
from unittest.mock import AsyncMock, patch

from core.interaction.probes.selection_probe import _SUBTYPE_SELECTORS, run_selection_probe


class _FakeControl:
    def __init__(self, *, label: str, visible: bool = True, is_filter_like: bool = True):
        self.label = label
        self.visible = visible
        self.is_filter_like = is_filter_like

    async def is_visible(self):
        return self.visible

    async def evaluate(self, script):
        if "hasDataFilter" in script:
            return self.is_filter_like
        if "tagName" in script:
            return "button"
        return None

    async def inner_text(self):
        return self.label

    async def get_attribute(self, name):
        if name == "aria-label":
            return self.label
        return ""

    async def click(self, **_kwargs):
        return None


class _FakeLocator:
    def __init__(self, controls):
        self._controls = controls

    async def count(self):
        return len(self._controls)

    def nth(self, index):
        return self._controls[index]


class _FakePage:
    def __init__(self, selector_map):
        self._selector_map = selector_map

    def locator(self, selector):
        return _FakeLocator(self._selector_map.get(selector, []))


class _ScopeRunner:
    is_scoped = True

    def __init__(self):
        self.interaction_scope = ["filters"]
        self.ran = []

    def record_run(self, key):
        self.ran.append(key)


def test_filters_probe_detects_tab_style_filter_controls():
    filters_selector = _SUBTYPE_SELECTORS["filters"]
    page = _FakePage(
        {
            filters_selector: [_FakeControl(label="Loans"), _FakeControl(label="Cards")],
        }
    )
    scope_runner = _ScopeRunner()

    async def _fake_eval(*_args, **kwargs):
        return {
            "scenario_id": "filters_tracking",
            "interaction_filter_key": "filters",
            "status": "PASS",
            "control_label": kwargs.get("control_label"),
            "element_metadata": {"control_label": kwargs.get("control_label")},
        }

    with patch(
        "core.interaction.probes.selection_probe.evaluate_probe_interaction",
        new=AsyncMock(side_effect=_fake_eval),
    ), patch(
        "core.interaction.probes.selection_probe.scroll_control_into_view_if_needed",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.selection_probe.log_subtype_probe_crawls",
        new=AsyncMock(),
    ):
        rows = asyncio.run(
            run_selection_probe(
                page,
                scope_runner=scope_runner,
                prescriptive_mode=True,
                platform="aep_websdk",
            )
        )

    assert len(rows) == 2
    assert all(row.get("scenario_id") == "filters_tracking" for row in rows)
    assert {row.get("control_label") for row in rows} == {"Loans", "Cards"}


def test_filters_probe_skips_non_filter_content_cards():
    filters_selector = _SUBTYPE_SELECTORS["filters"]
    page = _FakePage(
        {
            filters_selector: [
                _FakeControl(label="All Articles", is_filter_like=True),
                _FakeControl(
                    label="COMMUNITY Xera Bank Launches Financial Literacy Programme...",
                    is_filter_like=False,
                ),
            ],
        }
    )
    scope_runner = _ScopeRunner()

    async def _fake_eval(*_args, **kwargs):
        return {
            "scenario_id": "filters_tracking",
            "interaction_filter_key": "filters",
            "status": "PASS",
            "control_label": kwargs.get("control_label"),
            "element_metadata": {"control_label": kwargs.get("control_label")},
        }

    with patch(
        "core.interaction.probes.selection_probe.evaluate_probe_interaction",
        new=AsyncMock(side_effect=_fake_eval),
    ), patch(
        "core.interaction.probes.selection_probe.scroll_control_into_view_if_needed",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.selection_probe.log_subtype_probe_crawls",
        new=AsyncMock(),
    ):
        rows = asyncio.run(
            run_selection_probe(
                page,
                scope_runner=scope_runner,
                prescriptive_mode=True,
                platform="aep_websdk",
            )
        )

    assert len(rows) == 1
    assert rows[0].get("control_label") == "All Articles"
