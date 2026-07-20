"""Popup trigger probing for nav dropdown / aria-haspopup openers."""

import asyncio
from unittest.mock import AsyncMock, patch

from core.audit.interaction_scope import InteractionScopeRunner, emit_scoped_missing_interaction_rows
from core.interaction.probes.popup_overlay_probe import run_popup_overlay_probe


class _FakeControl:
    def __init__(self, *, label: str, visible: bool = True, tag: str = "button"):
        self.label = label
        self.visible = visible
        self.tag = tag

    async def is_visible(self):
        return self.visible

    async def evaluate(self, script):
        if "tagName" in script:
            return self.tag
        if "querySelectorAll" in script:
            return False
        return None

    async def inner_text(self):
        return self.label

    async def get_attribute(self, name):
        if name == "aria-label":
            return self.label
        if name == "role":
            return "button" if self.tag == "button" else ""
        if name == "aria-expanded":
            return "false"
        return ""

    async def click(self, **_kwargs):
        return None

    async def element_handle(self):
        return None

    def locator(self, _selector):
        return self


class _FakeLocator:
    def __init__(self, controls):
        self._controls = controls

    async def count(self):
        return len(self._controls)

    def nth(self, index):
        return self._controls[index]


class _FakePage:
    def __init__(self, controls):
        self._controls = controls

    def locator(self, _selector):
        return _FakeLocator(self._controls)


def test_popup_trigger_probe_detects_nav_dropdown_toggles():
    page = _FakePage(
        [
            _FakeControl(label="Products"),
            _FakeControl(label="Help & Support"),
        ]
    )
    scope_runner = InteractionScopeRunner(interaction_scope=["popup"])

    async def _fake_eval(*_args, **kwargs):
        return {
            "scenario_id": "popup_tracking",
            "interaction_filter_key": "popup",
            "status": "PASS",
            "control_label": kwargs.get("control_label"),
        }

    with patch(
        "core.interaction.probes.popup_overlay_probe.evaluate_probe_interaction",
        new=AsyncMock(side_effect=_fake_eval),
    ), patch(
        "core.interaction.probes.popup_overlay_probe.scroll_control_into_view_if_needed",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.popup_overlay_probe.log_subtype_probe_crawls",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.popup_overlay_probe._run_selector_subtype",
        new=AsyncMock(return_value=[]),
    ):
        rows = asyncio.run(
            run_popup_overlay_probe(
                page,
                scope_runner=scope_runner,
                prescriptive_mode=True,
                platform="aep_websdk",
            )
        )

    assert len(rows) == 2
    assert all(row.get("interaction_filter_key") == "popup" for row in rows)
    assert {row.get("control_label") for row in rows} == {"Products", "Help & Support"}


def test_popup_scope_does_not_emit_not_present_when_triggers_probed():
    runner = InteractionScopeRunner(interaction_scope=["popup"])
    gaps = emit_scoped_missing_interaction_rows(
        [
            {
                "scenario_id": "popup_tracking",
                "interaction_filter_key": "popup",
                "control_label": "Products",
            }
        ],
        runner,
        "http://localhost:8001/about.html",
    )
    assert gaps == []
