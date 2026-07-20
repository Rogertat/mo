"""Tab probe coverage — all visible tabs should be exercised, not just the first two."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from core.interaction.probes.selection_probe import MAX_TAB_PROBES, _run_tabs_subtype


class _FakeControl:
    def __init__(self, *, label: str, selected: bool = False, visible: bool = True):
        self.label = label
        self.selected = selected
        self.visible = visible
        self.clicked = False

    async def is_visible(self):
        return self.visible

    async def inner_text(self):
        return self.label

    async def get_attribute(self, name):
        if name == "aria-label":
            return ""
        if name == "aria-selected":
            return "true" if self.selected else "false"
        return ""

    async def evaluate(self, script, *_args):
        if "tagName" in script:
            return "button"
        if "tablist" in script:
            return False
        return None

    async def element_handle(self):
        return None

    async def click(self, **_kwargs):
        self.clicked = True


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

    async def wait_for_timeout(self, _ms):
        return None


def _run(controls):
    page = _FakePage(controls)
    with patch(
        "core.interaction.probes.selection_probe.scroll_control_into_view_if_needed",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.selection_probe.evaluate_probe_interaction",
        new=AsyncMock(side_effect=lambda *_a, **kw: {"control_label": kw.get("control_label")}),
    ):
        return asyncio.run(
            _run_tabs_subtype(
                page,
                selector='[role="tab"]',
                prescriptive_mode=True,
                platform="adobe_launch",
                session=None,
                audit_logger=None,
            )
        )


def test_tabs_probe_covers_all_four_controls():
    controls = [
        _FakeControl(label="General", selected=True),
        _FakeControl(label="Accounts"),
        _FakeControl(label="Loans"),
        _FakeControl(label="Digital Banking"),
    ]
    rows = _run(controls)
    labels = [row["control_label"] for row in rows]
    assert labels == ["Accounts", "Digital Banking", "Loans", "General"]


def test_tabs_probe_respects_max_but_exceeds_old_limit_of_two():
    controls = [_FakeControl(label=f"Tab {i}") for i in range(1, 8)]
    rows = _run(controls)
    assert len(rows) == len(controls)
    assert len(rows) <= MAX_TAB_PROBES


def test_tabs_probe_dedupes_duplicate_labels():
    controls = [
        _FakeControl(label="General", selected=True),
        _FakeControl(label="General"),
        _FakeControl(label="Accounts"),
    ]
    rows = _run(controls)
    labels = [row["control_label"] for row in rows]
    assert labels.count("General") == 1
    assert "Accounts" in labels
