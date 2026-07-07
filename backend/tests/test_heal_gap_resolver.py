"""Unit tests for ``services.launch_auto_heal.core.gap_resolver``.

Matrix coverage per Dynamic Fix Guide §3.2.1:

  * Every ``GapCode`` × ``Platform`` (launch, gtm) produces the expected
    ``HealFixAction`` shape.
  * AEP raises ``AEPNotSupported``.
  * ``interaction_filter_key: None`` raises ``HealResolutionBlocked``.
  * ``decide_beacon_type`` follows §12.3 decision matrix.
  * ``is_heal_blocked`` returns the right reasons for null / no_blueprint /
    unclassified.
  * Every active ``interaction_filter_key`` returns non-empty actions when a
    contract is supplied (Dynamic Fix Guide §10.1).
"""

from __future__ import annotations

import pytest

from services.launch_auto_heal.core.gap_resolver import (
    AEPNotSupported,
    FIX_ACTION_TYPES,
    GapCode,
    HealResolutionBlocked,
    Platform,
    ResolveContext,
    build_fix_payload,
    decide_beacon_type,
    is_heal_blocked,
    new_correlation_id,
    resolve_heal_actions,
    severity_weight,
)
from services.tracking_contract_generator import TrackingContract


# ---------------------------------------------------------------------------
# Fixtures.
# ---------------------------------------------------------------------------


def _make_contract(
    *,
    interaction_filter_key: str = "cta",
    platform: str = "launch",
    event_trigger_type: str = "click",
    beacon_type: str | None = None,
    datalayer_root: str = "internalCampaign",
    datalayer_event_name: str = "internalcampaignClick",
    required_fields: tuple[str, ...] = ("ctatext", "category"),
) -> TrackingContract:
    return TrackingContract(
        interaction_filter_key=interaction_filter_key,
        platform=platform,
        expected_datalayer_push={"ctatext": "Contact Us", "category": "Internal Campaign"},
        datalayer_event_name=datalayer_event_name,
        datalayer_root=datalayer_root,
        event_trigger_type=event_trigger_type,
        beacon_type=beacon_type,
        required_field_paths=list(required_fields),
        dimension_mappings=[{"path": "internalCampaign.ctatext", "dimension": "cta_text"}],
        issue_types=["Button / CTA"],
    )


def _context(
    *,
    gap_code: GapCode,
    platform: Platform = Platform.LAUNCH,
    interaction_filter_key: str = "cta",
    contract: TrackingContract | None = None,
    element_context: dict | None = None,
) -> ResolveContext:
    return ResolveContext(
        interaction_filter_key=interaction_filter_key,
        gap_code=gap_code,
        expected_contract=contract or _make_contract(),
        platform=platform,
        element_context=element_context or {"tag_name": "a", "href": "https://example.com/contact"},
    )


# ---------------------------------------------------------------------------
# beacon-type decision matrix (Dynamic Fix Guide §12.3 / Plan §12.3).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "trigger,tag,href,expected",
    [
        ("pageload", "*", None, "page"),
        ("page_view", "*", None, "page"),
        ("click", "a", "https://x", "lnk_o"),
        ("click", "button", None, "o"),
        ("click", "a", None, "o"),
        ("scroll", "div", None, "o"),
        ("mouseover", "span", None, "o"),
        ("focus", "input", None, "o"),
        ("submit", "form", None, "o"),
    ],
)
def test_decide_beacon_type_matrix(trigger, tag, href, expected):
    contract = _make_contract(event_trigger_type=trigger)
    assert decide_beacon_type(contract, {"tag_name": tag, "href": href}) == expected


def test_decide_beacon_type_contract_wins():
    contract = _make_contract(event_trigger_type="pageload", beacon_type="o")
    assert decide_beacon_type(contract, {}) == "o"


# ---------------------------------------------------------------------------
# is_heal_blocked.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "gap_code,key,expected_reason",
    [
        (GapCode.MISSING_TRACKING, None, "interaction_filter_key is null"),
        (GapCode.NO_BLUEPRINT, "cta", "No tracking blueprint available"),
        (GapCode.UNCLASSIFIED_ELEMENT, "cta", "classification fix required"),
        (GapCode.MISSING_TRACKING, "cta", None),
        (GapCode.WRONG_BEACON_TYPE, "scroll", None),
    ],
)
def test_is_heal_blocked(gap_code, key, expected_reason):
    reason = is_heal_blocked(gap_code, key)
    if expected_reason is None:
        assert reason is None
    else:
        assert reason and expected_reason in reason


# ---------------------------------------------------------------------------
# Resolve actions — gap × platform matrix.
# ---------------------------------------------------------------------------


EXPECTED_LAUNCH_PLANS = {
    GapCode.MISSING_TRACKING: ["datalayer_snippet", "launch_data_element", "launch_rule", "launch_send_beacon"],
    GapCode.MISSING_DATALAYER: ["datalayer_snippet", "launch_rule"],
    GapCode.WRONG_EVENT: ["launch_rule"],
    GapCode.WRONG_BEACON_TYPE: ["launch_send_beacon"],
    GapCode.MISSING_FIELD: ["launch_data_element", "launch_rule"],
    GapCode.DUPLICATE_TRACKING: ["launch_rule"],
    # UNCLASSIFIED_ELEMENT + NO_BLUEPRINT raise HealResolutionBlocked
    # before actions are produced — covered by test_resolve_blocked_*.
}

EXPECTED_GTM_PLANS = {
    GapCode.MISSING_TRACKING: ["datalayer_snippet", "gtm_trigger", "gtm_tag"],
    GapCode.MISSING_DATALAYER: ["datalayer_snippet", "gtm_trigger"],
    GapCode.WRONG_EVENT: ["gtm_tag"],
    GapCode.WRONG_BEACON_TYPE: [],
    GapCode.MISSING_FIELD: ["gtm_tag"],
    GapCode.DUPLICATE_TRACKING: ["gtm_tag"],
    # UNCLASSIFIED_ELEMENT + NO_BLUEPRINT raise HealResolutionBlocked.
}


@pytest.mark.parametrize("gap_code,expected_plan", list(EXPECTED_LAUNCH_PLANS.items()))
def test_resolve_actions_launch(gap_code, expected_plan):
    actions = resolve_heal_actions(_context(gap_code=gap_code, platform=Platform.LAUNCH))
    assert [a.action_type for a in actions] == expected_plan
    for action in actions:
        assert action.action_type in FIX_ACTION_TYPES
        assert action.payload["correlation_id"]
        if action.requires_site_change:
            assert action.payload.get("push_statement")


@pytest.mark.parametrize("gap_code,expected_plan", list(EXPECTED_GTM_PLANS.items()))
def test_resolve_actions_gtm(gap_code, expected_plan):
    actions = resolve_heal_actions(_context(gap_code=gap_code, platform=Platform.GTM))
    assert [a.action_type for a in actions] == expected_plan
    for action in actions:
        # GTM never produces beacon actions, only tag/trigger.
        assert "launch" not in action.action_type


# ---------------------------------------------------------------------------
# Block guards.
# ---------------------------------------------------------------------------


def test_resolve_blocked_when_key_null():
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_context(gap_code=GapCode.MISSING_TRACKING, interaction_filter_key=""))


def test_resolve_blocked_when_no_blueprint():
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_context(gap_code=GapCode.NO_BLUEPRINT))


def test_resolve_blocked_when_unclassified():
    with pytest.raises(HealResolutionBlocked):
        resolve_heal_actions(_context(gap_code=GapCode.UNCLASSIFIED_ELEMENT))


def test_resolve_blocked_for_aep(monkeypatch):
    # Asserts the flag-OFF default — pin it, or a dev .env left with
    # AEP_HEAL_ENABLED=1 after live testing flips the expectation.
    monkeypatch.setenv("AEP_HEAL_ENABLED", "false")
    with pytest.raises(AEPNotSupported):
        resolve_heal_actions(_context(gap_code=GapCode.MISSING_TRACKING, platform=Platform.AEP))


# ---------------------------------------------------------------------------
# Active-subtype coverage — Dynamic Fix Guide §10.1.
# ---------------------------------------------------------------------------


ACTIVE_SUBTYPES_CLICK = [
    "button_click", "text_link", "logo_home", "cta", "card_click", "hero_banner", "popup",
    "click_phone", "click_whatsapp", "dropdown", "location", "click_to_top", "image_click",
]
ACTIVE_SUBTYPES_HOVER = ["hover", "hover_animation", "hover_tooltip", "hover_dropdown", "hover_zoom"]
ACTIVE_SUBTYPES_SCROLL = [
    "scroll", "horizontal_scroll", "infinite_scroll", "sticky_scroll",
    "scroll_reveal_animation", "parallax_scroll",
]  # noqa: E501


def _make_subtype_contract(key: str, platform: str = "launch") -> TrackingContract:
    overrides = {
        "scroll": ("scrollDepth", "scroll", "scroll", "lnk_o"),
        "horizontal_scroll": ("horizontalScroll", "scroll", "scroll", "o"),
        "infinite_scroll": ("infiniteScroll", "scroll", "scroll", "o"),
        "sticky_scroll": ("stickyScroll", "scroll", "scroll", "o"),
        "scroll_reveal_animation": ("scrollReveal", "scroll", "scroll", "o"),
        "parallax_scroll": ("parallaxScroll", "scroll", "scroll", "o"),
        "hover": ("hover", "hover", "mouseover", "o"),
        "hover_animation": ("hoverAnimation", "hover", "mouseover", "o"),
        "hover_tooltip": ("hoverTooltip", "hover", "mouseover", "o"),
        "hover_dropdown": ("hoverDropdown", "hover", "mouseover", "o"),
        "hover_zoom": ("hoverZoom", "hover", "mouseover", "o"),
        "page_load": ("pageLoad", "page", "pageload", "page"),
    }
    if key in overrides:
        event, root, trigger, beacon = overrides[key]
    else:
        event, root, trigger, beacon = (f"{key}Evt", "internalCampaign", "click", "lnk_o")
    return TrackingContract(
        interaction_filter_key=key,
        platform=platform,
        expected_datalayer_push={},
        datalayer_event_name=event,
        datalayer_root=root,
        event_trigger_type=trigger,
        beacon_type=beacon,
        required_field_paths=[],
        issue_types=[],
    )


@pytest.mark.parametrize("subtype", ACTIVE_SUBTYPES_CLICK + ACTIVE_SUBTYPES_HOVER + ACTIVE_SUBTYPES_SCROLL + ["page_load"])
@pytest.mark.parametrize("platform", [Platform.LAUNCH, Platform.GTM])
def test_active_subtype_produces_actions(subtype, platform):
    contract = _make_subtype_contract(subtype, platform=platform.value)
    ctx = ResolveContext(
        interaction_filter_key=subtype,
        gap_code=GapCode.MISSING_TRACKING,
        expected_contract=contract,
        platform=platform,
        element_context={"tag_name": "a", "href": "https://example.com/x"} if platform is Platform.LAUNCH else {},
    )
    actions = resolve_heal_actions(ctx)
    assert actions, f"No actions for {subtype} on {platform.value}"
    # Every action carries a correlation ID.
    for action in actions:
        assert action.payload["correlation_id"]


# ---------------------------------------------------------------------------
# build_fix_payload + new_correlation_id + severity_weight.
# ---------------------------------------------------------------------------


def test_build_fix_payload_includes_beacon_decision():
    contract = _make_contract()
    payload = build_fix_payload(contract, {"tag_name": "a", "href": "https://x"})
    assert payload["beacon_type"] == "lnk_o"
    assert payload["datalayer_event_name"] == "internalcampaignClick"


def test_new_correlation_id_is_unique():
    ids = {new_correlation_id() for _ in range(50)}
    assert len(ids) == 50


@pytest.mark.parametrize(
    "gap_code,expected_weight",
    [
        (GapCode.MISSING_TRACKING, 5),
        (GapCode.MISSING_DATALAYER, 4),
        (GapCode.WRONG_BEACON_TYPE, 3),
        (GapCode.WRONG_EVENT, 3),
        (GapCode.MISSING_FIELD, 2),
        (GapCode.DUPLICATE_TRACKING, 2),
        (GapCode.UNCLASSIFIED_ELEMENT, 0),
        (GapCode.NO_BLUEPRINT, 0),
    ],
)
def test_severity_weights(gap_code, expected_weight):
    assert severity_weight(gap_code) == expected_weight


# ---------------------------------------------------------------------------
# Rollback hook.
# ---------------------------------------------------------------------------


def test_rollback_without_handler_returns_false():
    from services.launch_auto_heal.core.gap_resolver import HealFixAction, rollback

    action = HealFixAction(action_type="launch_rule", priority=20)
    assert rollback(action) is False


def test_rollback_with_handler_runs_and_returns_true():
    from services.launch_auto_heal.core.gap_resolver import (
        HealFixAction,
        Platform,
        register_rollback_handler,
        rollback,
    )

    called = []

    def handler(action: HealFixAction) -> bool:
        called.append(action.action_type)
        return True

    register_rollback_handler("launch_rule", handler)
    assert rollback(HealFixAction(action_type="launch_rule", priority=20)) is True
    assert called == ["launch_rule"]
