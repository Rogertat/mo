"""Popup trigger probing for modal/dialog openers (not nav dropdown menus)."""

import asyncio
from unittest.mock import AsyncMock, patch

from core.audit.interaction_scope import InteractionScopeRunner, emit_scoped_missing_interaction_rows
from core.interaction.probes.popup_overlay_probe import run_popup_overlay_probe


class _FakeControl:
    def __init__(
        self,
        *,
        label: str,
        visible: bool = True,
        tag: str = "button",
        cls: str = "",
        attrs: dict | None = None,
        is_dropdown: bool = False,
    ):
        self.label = label
        self.visible = visible
        self.tag = tag
        self.cls = cls
        self.attrs = dict(attrs or {})
        self.is_dropdown = is_dropdown

    async def is_visible(self):
        return self.visible

    async def evaluate(self, script):
        if "__popup_dropdown_opener_check__" in script:
            return self.is_dropdown
        if "tagName" in script and "data-leader-id" not in script:
            return self.tag
        if "data-leader-id" in script and "closest" in script:
            return self.attrs.get("data-leader-id", "")
        if "closest" in script and "team-card" in script:
            return self.label.split(" View Profile")[0].strip()
        if "querySelector" in script:
            return self.label.split(" View Profile")[0].strip()
        if "tagName" in script:
            return self.tag
        return None

    async def inner_text(self):
        return self.label

    async def get_attribute(self, name):
        if name == "class":
            return self.cls
        return self.attrs.get(name, "")

    async def click(self, **_kwargs):
        return None

    async def element_handle(self):
        return None

    def locator(self, _selector):
        return self


class _FakeSelectorLocator:
    def __init__(self, controls):
        self._controls = controls

    @property
    def first(self):
        return self.nth(0)

    async def count(self):
        return len(self._controls)

    def nth(self, index):
        return self._controls[index]


class _FakePage:
    def __init__(self, *, selector_controls=None, clickable_controls=None, modal_opener_meta=None):
        self._selector_controls = list(selector_controls or [])
        self._clickable_controls = list(clickable_controls or [])
        self._modal_opener_meta = list(modal_opener_meta or [])

    async def evaluate(self, script, *_args, **_kwargs):
        if "__popup_discovery_prep__" in script:
            return None
        if "data-audit-popup-opener" in script or "ATTR" in script:
            return self._modal_opener_meta
        return []

    def locator(self, selector):
        if "data-audit-popup-opener" in selector:
            stamp = selector.split('"')[1] if '"' in selector else "1"
            idx = max(0, int(stamp) - 1)
            controls = self._modal_opener_meta_controls()
            if idx < len(controls):
                return _FakeSelectorLocator([controls[idx]])
            return _FakeSelectorLocator([])
        if (
            "team-card" in selector
            or "data-popup" in selector
            or "data-modal" in selector
            or "data-product" in selector
        ):
            return _FakeSelectorLocator(self._selector_controls)
        return _FakeSelectorLocator(self._clickable_controls)

    def _modal_opener_meta_controls(self):
        if self._modal_opener_meta and self._selector_controls:
            return self._selector_controls
        return self._clickable_controls


def test_popup_trigger_probe_skips_nav_dropdown_toggles():
    page = _FakePage(
        clickable_controls=[
            _FakeControl(label="Products ▾", cls="nav-dropdown-toggle", is_dropdown=True),
            _FakeControl(label="Help & Support ▾", cls="nav-dropdown-toggle", is_dropdown=True),
        ]
    )
    scope_runner = InteractionScopeRunner(interaction_scope=["popup"])

    with patch(
        "core.interaction.probes.popup_overlay_probe.evaluate_probe_interaction",
        new=AsyncMock(),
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

    assert rows == []


def test_popup_trigger_probe_detects_view_profile_modal_openers():
    page = _FakePage(
        selector_controls=[
            _FakeControl(
                label="Arun Mehta Managing Director View Profile",
                tag="div",
                cls="team-card profile-card",
                attrs={"data-leader-id": "1"},
            ),
            _FakeControl(
                label="Priya Nair Chief Financial Officer View Profile",
                tag="div",
                cls="team-card profile-card",
                attrs={"data-leader-id": "2"},
            ),
        ],
        clickable_controls=[
            _FakeControl(
                label="Arun Mehta Managing Director View Profile",
                tag="div",
                cls="team-card profile-card",
                attrs={"data-leader-id": "1"},
            ),
            _FakeControl(
                label="Priya Nair Chief Financial Officer View Profile",
                tag="div",
                cls="team-card profile-card",
                attrs={"data-leader-id": "2"},
            ),
        ],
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
    ), patch(
        "core.interaction.cta_engine.read_cta_context_fields",
        new=AsyncMock(return_value={"section_heading": "Leadership"}),
    ), patch(
        "core.interaction.element_selector.stamp_live_selector_on_element",
        new=AsyncMock(side_effect=lambda control, payload: payload),
    ), patch(
        "core.interaction.element_selector.build_element_selector",
        new=AsyncMock(return_value={"selector": "div.team-card"}),
    ), patch(
        "core.interaction.cta_engine.escape_popup",
        new=AsyncMock(),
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
    assert {row.get("control_label") for row in rows} == {"View Profile"}


def test_popup_trigger_probe_detects_apply_now_express_interest_modal():
    apply_buttons = [
        _FakeControl(
            label="Apply Now",
            tag="button",
            cls="btn btn-primary",
            attrs={"data-product": "savings", "data-audit-popup-opener": "1"},
        ),
        _FakeControl(
            label="Apply Now",
            tag="button",
            cls="btn btn-primary",
            attrs={"data-product": "home-loan", "data-audit-popup-opener": "2"},
        ),
    ]
    page = _FakePage(
        selector_controls=apply_buttons,
        clickable_controls=apply_buttons,
        modal_opener_meta=[
            {
                "stamp": "1",
                "text": "Apply Now",
                "modalTitle": "Express Interest",
                "modalId": "applyModal",
                "popupName": "Express Interest",
                "product": "savings",
                "sectionTitle": "Savings Account",
            },
            {
                "stamp": "2",
                "text": "Apply Now",
                "modalTitle": "Express Interest",
                "modalId": "applyModal",
                "popupName": "Express Interest",
                "product": "home-loan",
                "sectionTitle": "Home Loan",
            },
        ],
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
    ), patch(
        "core.interaction.cta_engine.read_cta_context_fields",
        new=AsyncMock(return_value={"section_heading": "Savings Account"}),
    ), patch(
        "core.interaction.element_selector.stamp_live_selector_on_element",
        new=AsyncMock(side_effect=lambda control, payload: payload),
    ), patch(
        "core.interaction.element_selector.build_element_selector",
        new=AsyncMock(return_value={"selector": "button[data-product='savings']"}),
    ), patch(
        "core.interaction.cta_engine.escape_popup",
        new=AsyncMock(),
    ), patch(
        "core.interaction.probes.popup_overlay_probe._cleanup_popup_opener_stamps",
        new=AsyncMock(),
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
    assert {row.get("control_label") for row in rows} == {"Apply Now"}


def test_popup_gather_keeps_all_apply_now_openers_with_same_label():
    """Each product card Apply Now must remain a distinct popup probe row."""
    import asyncio as aio

    from core.interaction.probes.popup_overlay_probe import _gather_popup_opener_controls

    products = [
        ("savings", "Savings Account"),
        ("current", "Current Account"),
        ("personal-loan", "Personal Loan"),
        ("home-loan", "Home Loan"),
        ("credit-card", "Credit Card"),
        ("fixed-deposit", "Fixed Deposit"),
    ]
    apply_buttons = [
        _FakeControl(
            label="Apply Now",
            tag="button",
            cls="btn btn-primary animate-on-scroll",
            visible=False,
            attrs={
                "data-product": slug,
                "data-apply-modal": "true",
                "data-audit-popup-opener": str(i + 1),
            },
        )
        for i, (slug, _title) in enumerate(products)
    ]
    page = _FakePage(
        selector_controls=apply_buttons,
        clickable_controls=apply_buttons,
        modal_opener_meta=[
            {
                "stamp": str(i + 1),
                "text": "Apply Now",
                "modalTitle": "Express Interest",
                "modalId": "applyModal",
                "popupName": "Express Interest",
                "product": slug,
                "sectionTitle": title,
            }
            for i, (slug, title) in enumerate(products)
        ],
    )
    candidates = aio.run(_gather_popup_opener_controls(page))
    assert len(candidates) == len(products)
    sections = {meta.get("section_title") for *_rest, meta in candidates}
    assert sections == {title for _slug, title in products}


def test_popup_scope_does_not_emit_not_present_when_triggers_probed():
    runner = InteractionScopeRunner(interaction_scope=["popup"])
    gaps = emit_scoped_missing_interaction_rows(
        [
            {
                "scenario_id": "popup_tracking",
                "interaction_filter_key": "popup",
                "control_label": "View Profile",
            }
        ],
        runner,
        "http://localhost:8001/about.html",
    )
    assert gaps == []


def test_popup_gather_dedupes_team_card_and_inner_view_profile_button():
    """Outer .team-card + inner View Profile button must yield ONE popup opener."""
    import asyncio as aio

    from core.interaction.probes.popup_overlay_probe import _gather_popup_opener_controls

    card = _FakeControl(
        label="Arun Mehta Managing Director View Profile",
        tag="div",
        cls="team-card profile-card",
        attrs={"data-leader-id": "1"},
    )
    button = _FakeControl(
        label="View Profile",
        tag="button",
        cls="team-view-profile",
        # Ancestor leader id resolved onto the button in real DOM; simulate here.
        attrs={"data-leader-id": "1"},
    )
    page = _FakePage(
        selector_controls=[card, button],
        clickable_controls=[card, button],
    )
    candidates = aio.run(_gather_popup_opener_controls(page))
    assert len(candidates) == 1
    control, label, tag, _meta = candidates[0]
    assert tag == "button"
    assert "view profile" in label.casefold()


def test_looks_like_popup_modal_opener_for_view_profile_and_apply_now():
    from core.interaction.probes.popup_overlay_probe import looks_like_popup_modal_opener

    assert looks_like_popup_modal_opener(
        label="View Profile",
        class_name="team-view-profile",
        attrs={"data-leader-id": "1"},
        tag="button",
    )
    assert looks_like_popup_modal_opener(
        label="Arun Mehta Managing Director View Profile",
        class_name="team-card profile-card",
        attrs={"data-leader-id": "1"},
        tag="div",
    )
    assert looks_like_popup_modal_opener(
        label="Apply Now",
        class_name="btn",
        attrs={"data-product": "savings", "data-apply-modal": "true"},
        tag="button",
    )
    # Plain card link that navigates should NOT be treated as a modal opener.
    assert not looks_like_popup_modal_opener(
        label="Learn More",
        class_name="product-card",
        attrs={},
        tag="a",
    )


def test_dropdown_discovery_does_not_imply_popup_present():
    runner = InteractionScopeRunner(interaction_scope=["popup"])
    gaps = emit_scoped_missing_interaction_rows(
        [],
        runner,
        "http://localhost:8001/about.html",
        inventory=[
            {
                "interaction_filter_key": "hover_dropdown",
                "element_metadata": {"class": "nav-dropdown-toggle"},
            }
        ],
    )
    assert len(gaps) == 1
    assert gaps[0].get("interaction_filter_key") == "popup"
