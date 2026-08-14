"""Image-click discovery/probe must include scroll-animated leadership cards."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, patch

from core.interaction.discovery.collectors.image_link_collector import (
    collect_image_link_candidates,
    prepare_page_for_image_discovery,
)
from core.interaction.probes.image_click_probe import (
    MAX_IMAGE_CLICK_PROBES,
    run_image_click_probe,
)


class _FakeControl:
    def __init__(self, *, label: str, visible: bool = True, cls: str = "team-card"):
        self._label = label
        self._visible = visible
        self._cls = cls

    async def is_visible(self) -> bool:
        return self._visible

    async def click(self, timeout: int = 2500, force: bool = False) -> None:
        return None

    async def evaluate(self, _script: str) -> Dict[str, Any]:
        return {
            "tag": "div",
            "text": self._label,
            "href": "",
            "aria_label": self._label,
            "selector": f"div.{self._cls}",
            "has_image": True,
            "id": "",
            "data_attrs": {},
        }


class _FakeLocator:
    def __init__(self, controls: List[_FakeControl]):
        self._controls = controls

    async def count(self) -> int:
        return len(self._controls)

    def nth(self, index: int) -> _FakeControl:
        return self._controls[index]


class _FakePage:
    def __init__(self, controls: List[_FakeControl]):
        self.url = "https://xerabankaep.xerago.com/about.html"
        self._controls = controls
        self.evaluate_calls: List[Any] = []

    def locator(self, _selector: str) -> _FakeLocator:
        return _FakeLocator(self._controls)

    async def evaluate(self, script: Any) -> None:
        self.evaluate_calls.append(script)
        # Mimic adding .visible so opacity-0 cards become Playwright-visible.
        for control in self._controls:
            if "animate-on-scroll" in control._cls and not control._visible:
                control._visible = True


def test_max_image_click_probes_covers_leadership_grid():
    assert MAX_IMAGE_CLICK_PROBES >= 4


def test_prepare_page_for_image_discovery_reveals_animate_on_scroll():
    page = _FakePage([])
    asyncio.run(prepare_page_for_image_discovery(page))
    assert page.evaluate_calls
    script = str(page.evaluate_calls[0])
    assert "animate-on-scroll" in script
    assert "visible" in script


def test_collect_image_link_candidates_includes_hidden_scroll_animated_cards():
    leaders = [
        _FakeControl(label="Arun Mehta Managing Director & CEO", visible=True),
        _FakeControl(label="Priya Nair Chief Financial Officer", visible=True),
        _FakeControl(
            label="Rajiv Sharma Chief Technology Officer",
            visible=False,
            cls="team-card animate-on-scroll",
        ),
        _FakeControl(
            label="Sunita Rao Chief Risk Officer",
            visible=False,
            cls="team-card animate-on-scroll",
        ),
    ]
    page = _FakePage(leaders)

    with patch(
        "core.interaction.element_selector.stamp_live_selector_on_element",
        new=AsyncMock(side_effect=lambda _node, element: element),
    ):
        candidates = asyncio.run(
            collect_image_link_candidates(page, page_url=page.url)
        )

    labels = {
        str(c.element_metadata.get("control_label") or "")
        for c in candidates
    }
    assert any("Arun Mehta" in label for label in labels)
    assert any("Priya Nair" in label for label in labels)
    assert any("Rajiv Sharma" in label for label in labels)
    assert any("Sunita Rao" in label for label in labels)
    assert len(candidates) == 4


def test_run_image_click_probe_audits_all_four_team_cards():
    leaders = [
        _FakeControl(label="Arun Mehta Managing Director & CEO"),
        _FakeControl(label="Priya Nair Chief Financial Officer"),
        _FakeControl(label="Rajiv Sharma Chief Technology Officer"),
        _FakeControl(label="Sunita Rao Chief Risk Officer"),
    ]
    page = _FakePage(leaders)
    inventory = [
        {
            "interaction_filter_key": "image_click",
            "link_kind": "image_click",
            "control_label": control._label,
            "text": control._label,
            "selector": f"div.team-card:nth-of-type({index + 1})",
        }
        for index, control in enumerate(leaders)
    ]

    async def _resolve(page_obj, item):
        label = str(item.get("control_label") or "")
        for control in page_obj._controls:
            if control._label == label:
                return control
        return None

    async def _evaluate_probe(*_args, **kwargs):
        return {
            "scenario_id": "image_click_tracking",
            "interaction_filter_key": "image_click",
            "control_label": kwargs.get("control_label") or "",
            "status": "FAIL",
        }

    with patch(
        "core.interaction.probes.image_click_probe.resolve_locator_from_discovery",
        new=_resolve,
    ), patch(
        "core.interaction.probes.image_click_probe.live_click_control_label",
        new=AsyncMock(side_effect=lambda control, fallback="Image link": control._label),
    ), patch(
        "core.interaction.probes.image_click_probe.evaluate_probe_interaction",
        new=_evaluate_probe,
    ), patch(
        "core.interaction.element_selector.stamp_live_selector_on_element",
        new=AsyncMock(side_effect=lambda _node, element: element),
    ), patch(
        "core.interaction.probes.image_click_probe.restore_page_if_navigated",
        new=AsyncMock(),
    ):
        rows = asyncio.run(
            run_image_click_probe(
                page,
                prescriptive_mode=True,
                platform="aep_websdk",
                interaction_inventory=inventory,
            )
        )

    assert len(rows) == 4
    labels = {str(row.get("control_label") or "") for row in rows}
    assert any("Arun Mehta" in label for label in labels)
    assert any("Priya Nair" in label for label in labels)
    assert any("Rajiv Sharma" in label for label in labels)
    assert any("Sunita Rao" in label for label in labels)
