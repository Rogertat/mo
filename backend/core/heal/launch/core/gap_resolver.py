"""Dynamic heal gap resolver.

The single source of truth for turning a prescriptive FAIL row into a list of
``HealFixAction`` items. Per the Dynamic Fix Guide §3.2 and §AEP-SCOPE this is:

  * contract-driven (no hardcoded event names per subtype),
  * gap-aware (each ``GapCode`` yields a different action set),
  * platform-aware but AEP-explicit (AEP raises until Phase 5 ships),
  * behaviour-equivalent for every active ``interaction_filter_key`` — adding a
    new subtype requires **zero** changes here when a blueprint exists.

Public API:
  * ``resolve_heal_actions(ctx: ResolveContext) -> List[HealFixAction]``
  * ``decide_beacon_type(contract, element) -> str``
  * ``is_heal_blocked(gap_code, key) -> Optional[str]``
  * ``build_fix_payload(contract, element) -> Dict[str, Any]``
  * ``build_datalayer_push_statement(...) -> str``
  * ``new_correlation_id() -> str``

See ``tests/test_heal_gap_resolver.py`` for the parametric matrix.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from core.audit.step_tracker import STATUS_FAILURE
from core.contract.comparator import (
    GAP_DUPLICATE_TRACKING,
    GAP_EXIT_LINK,
    GAP_MISSING_DATALAYER,
    GAP_MISSING_FIELD,
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    GAP_UNCLASSIFIED_ELEMENT,
    GAP_WRONG_BEACON_TYPE,
    GAP_WRONG_EVENT,
)
from core.contract.payload_path_resolver import resolve_datalayer_field_path
from core.contract.generator import TrackingContract


# ---------------------------------------------------------------------------
# Enums and dataclasses — the public types from Dynamic Fix Guide §3.2.1.
# ---------------------------------------------------------------------------


class Platform(str, Enum):
    """Supported analytics platforms. AEP is intentionally explicit."""

    LAUNCH = "launch"
    GTM = "gtm"
    AEP = "aep"


class GapCode(str, Enum):
    """Mirror of ``tracking_contract_comparator.GAP_*`` constants, as an enum."""

    MISSING_TRACKING = GAP_MISSING_TRACKING
    MISSING_DATALAYER = GAP_MISSING_DATALAYER
    WRONG_EVENT = GAP_WRONG_EVENT
    WRONG_BEACON_TYPE = GAP_WRONG_BEACON_TYPE
    EXIT_LINK = GAP_EXIT_LINK
    MISSING_FIELD = GAP_MISSING_FIELD
    DUPLICATE_TRACKING = GAP_DUPLICATE_TRACKING
    UNCLASSIFIED_ELEMENT = GAP_UNCLASSIFIED_ELEMENT
    NO_BLUEPRINT = GAP_NO_BLUEPRINT


# Allowed ``HealFixAction.action_type`` values. Mirrors Dynamic Fix Guide §3.2.1.
FIX_ACTION_TYPES = (
    "classify_only",
    "datalayer_snippet",
    "launch_rule",
    "launch_send_beacon",
    "launch_data_element",
    "gtm_tag",
    "gtm_trigger",
    "aep_rule",
)


@dataclass
class HealFixAction:
    action_type: str
    priority: int
    payload: Dict[str, Any] = field(default_factory=dict)
    rationale: str = ""
    requires_site_change: bool = False
    rollback_token: Optional[str] = None


@dataclass
class ResolveContext:
    """Immutable input for the resolver."""

    interaction_filter_key: str
    gap_code: GapCode
    expected_contract: TrackingContract
    platform: Platform
    element_context: Dict[str, Any] = field(default_factory=dict)
    registry_profile: Optional[Dict[str, Any]] = None
    correlation_id: Optional[str] = None


class HealResolutionBlocked(Exception):
    """Raised when heal must not proceed (null key, no_blueprint, unclassified)."""


class AEPNotSupported(NotImplementedError):
    """AEP heal is out of MVP scope — see Dynamic Fix Guide §AEP-SCOPE."""


# ---------------------------------------------------------------------------
# Beacon-type decision (Dynamic Fix Guide §12.3 / Plan §12.3).
# ---------------------------------------------------------------------------


_BEACON_PAGE = "page"           # ``s.t()`` for page loads — never ``s.tl``.
_BEACON_LNK_O = "lnk_o"         # ``s.tl`` link with object, ``pe=lnk_o``.
_BEACON_OTHER = "o"             # ``s.tl`` other, ``pe=o``. Safe default.

_PAGE_TRIGGERS = frozenset({"pageload", "page_view", "dom_ready"})
_SCROLL_LIKE = frozenset({"scroll", "mouseover", "mouseenter", "focus", "blur", "keypress"})


def decide_beacon_type(
    contract: TrackingContract,
    element_context: Optional[Dict[str, Any]] = None,
) -> str:
    """Pick the AppMeasurement ``pe=`` value. NEVER blanket ``link``.

    Rules (Dynamic Fix Guide §12.3):

    * Contract-specified ``beacon_type`` always wins.
    * Page-load triggers use the ``s.t()`` page beacon.
    * ``<a href="...">`` ⇒ ``lnk_o`` (proper link).
    * ``<button>`` / no href / programmatic ⇒ ``o``.
    * Scrolls / hovers / form-like events ⇒ ``o`` — never ``link``.
    """
    if contract.beacon_type:
        return contract.beacon_type
    trigger = (contract.event_trigger_type or "").lower()
    if trigger in _PAGE_TRIGGERS:
        return _BEACON_PAGE
    element = element_context or {}
    tag = str(element.get("tag_name") or element.get("tag") or "").lower()
    href = element.get("href")
    if tag == "a" and href:
        return _BEACON_LNK_O
    if trigger in _SCROLL_LIKE:
        return _BEACON_OTHER
    if tag in {"button", "input"} or not href:
        return _BEACON_OTHER
    return _BEACON_OTHER


# ---------------------------------------------------------------------------
# Block checks (Dynamic Fix Guide §3.2.1 ``is_heal_blocked``).
# ---------------------------------------------------------------------------


def is_heal_blocked(
    gap_code: GapCode,
    interaction_filter_key: Optional[str],
) -> Optional[str]:
    """Return a user-visible reason if heal must not run, else ``None``."""
    if not interaction_filter_key:
        return "Interaction is not classified yet (interaction_filter_key is null)."
    if gap_code is GapCode.NO_BLUEPRINT:
        return "No tracking blueprint available for this interaction."
    if gap_code is GapCode.UNCLASSIFIED_ELEMENT:
        return "Discovery could not classify the element; classification fix required before heal."
    return None


# ---------------------------------------------------------------------------
# Correlation IDs and rollback tokens.
# ---------------------------------------------------------------------------


def new_correlation_id() -> str:
    """Random correlation ID threaded into Launch custom eVar / runtime proof."""
    return f"heal-{secrets.token_hex(8)}"


def _new_rollback_token(action: HealFixAction) -> str:
    return f"rollback-{action.action_type}-{secrets.token_hex(6)}"


# ---------------------------------------------------------------------------
# Payload builder — subtype-agnostic. Dynamic Fix Guide §3.2.1 / §5.1.
# ---------------------------------------------------------------------------


def build_fix_payload(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build the contract-driven payload shared by every ``HealFixAction``."""
    element = element or {}
    return {
        "datalayer_root": contract.datalayer_root,
        "datalayer_event_name": contract.datalayer_event_name,
        "expected_push": dict(contract.expected_datalayer_push),
        "event_trigger_type": contract.event_trigger_type,
        "beacon_type": decide_beacon_type(contract, element),
        "required_field_paths": list(contract.required_field_paths),
        "dimension_mappings": list(contract.dimension_mappings),
        "element_bindings": {
            "text": element.get("text"),
            "href": element.get("href"),
            "tag_name": element.get("tag_name"),
            "placement_id": element.get("placement_id"),
        },
    }


# ---------------------------------------------------------------------------
# Action builders — one per ``FixActionType``. Each is a pure function over
# ``ResolveContext`` and returns a configured ``HealFixAction`` (or ``None``
# if the action is a no-op for that platform / contract shape).
#
# Adding a new subtype must NOT add a new builder. These are the *only* action
# shapes the system produces.
# ---------------------------------------------------------------------------


def _action_classify_only(ctx: ResolveContext) -> HealFixAction:
    return HealFixAction(
        action_type="classify_only",
        priority=1,
        payload={"interaction_filter_key": ctx.interaction_filter_key},
        rationale=(
            "Discovery could not subtype this element. Fix the collector or "
            "taxonomy; no deploy required."
        ),
        requires_site_change=False,
    )


def build_datalayer_push_statement(
    *,
    push_event: str,
    datalayer_root: str,
    expected_push: Any,
    platform: str = "",
    data_layer_namespace: str = "",
) -> str:
    """
    Build a CMS-ready data-layer push snippet from the contract.

    When ``expected_push`` already contains the nested root object (e.g.
    ``{event, scroll: {...}}``), use it as-is. Flat field maps are nested
    under ``datalayer_root`` so paths like ``scroll.subtype`` stay correct.
    Namespace comes from site-observed provenance when present, else the
    platform default (Adobe → adobeDataLayer, GTM → dataLayer).
    """
    expected = dict(expected_push) if isinstance(expected_push, dict) else {}
    root = str(datalayer_root or "").strip()
    event_name = str(push_event or "").strip()

    if root and isinstance(expected.get(root), dict):
        push_obj: Dict[str, Any] = dict(expected)
        if event_name:
            push_obj.setdefault("event", event_name)
    elif root:
        nested = {k: v for k, v in expected.items() if k != "event"}
        push_obj = {"event": event_name, root: nested} if event_name else {root: nested}
    else:
        push_obj = dict(expected)
        if event_name:
            push_obj.setdefault("event", event_name)

    serialized = json.dumps(push_obj, ensure_ascii=False)
    from core.contract.data_layer_globals import window_push_statement

    return window_push_statement(
        serialized,
        observed=data_layer_namespace,
        platform=platform,
    )


def _action_datalayer_snippet(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    element = ctx.element_context
    push_event = contract.datalayer_event_name
    root = contract.datalayer_root
    payload = build_fix_payload(contract, element)
    provenance = (
        contract.provenance if isinstance(getattr(contract, "provenance", None), dict) else {}
    )
    push_statement = build_datalayer_push_statement(
        push_event=str(push_event or ""),
        datalayer_root=str(root or ""),
        expected_push=payload.get("expected_push"),
        platform=str(getattr(contract, "platform", "") or ""),
        data_layer_namespace=str(provenance.get("data_layer_namespace") or ""),
    )
    rationale = (
        f"Site must push dataLayer event '{push_event}' on this interaction. "
        "Drop the snippet into your CMS template or component handler."
    )
    return HealFixAction(
        action_type="datalayer_snippet",
        priority=10,
        payload={**payload, "push_statement": push_statement},
        rationale=rationale,
        requires_site_change=True,
    )


def _action_launch_rule(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    payload = build_fix_payload(contract, ctx.element_context)
    payload["conditions"] = [
        f"event equals '{contract.datalayer_event_name}'",
    ]
    payload["set_variables"] = [
        {
            "path": resolve_datalayer_field_path(contract.datalayer_root, path),
            "value": "<see field_bindings>",
        }
        for path in contract.required_field_paths
    ]
    if ctx.correlation_id:
        payload["correlation_eVar"] = {
            "eVar": "_heal_correlation",
            "value": ctx.correlation_id,
        }
    return HealFixAction(
        action_type="launch_rule",
        priority=20 if ctx.gap_code is GapCode.MISSING_TRACKING else 15,
        payload=payload,
        rationale=(
            f"Add Launch rule that listens for '{contract.datalayer_event_name}' "
            "and forwards Set Variables to the beacon."
        ),
    )


def _action_launch_send_beacon(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    payload = build_fix_payload(contract, ctx.element_context)
    payload["link_url"] = ctx.element_context.get("href")
    payload["link_name"] = ctx.element_context.get("text") or contract.datalayer_event_name
    return HealFixAction(
        action_type="launch_send_beacon",
        priority=25,
        payload=payload,
        rationale=(
            f"Send Beacon action — type='{payload['beacon_type']}'. NEVER override "
            "to page view; see Dynamic Fix Guide §12.3."
        ),
    )


def _action_launch_data_element(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    payload = build_fix_payload(contract, ctx.element_context)
    payload["data_elements"] = [
        {
            "name": resolve_datalayer_field_path(contract.datalayer_root, path),
            "path": resolve_datalayer_field_path(contract.datalayer_root, path),
            "default_value": "",
        }
        for path in contract.required_field_paths
    ]
    return HealFixAction(
        action_type="launch_data_element",
        priority=18,
        payload=payload,
        rationale="Add data elements for the contract's required_field_paths.",
    )


def _action_gtm_tag(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    payload = build_fix_payload(contract, ctx.element_context)
    payload["tag_type"] = "ga4_event"
    payload["event_name"] = contract.datalayer_event_name
    payload["event_parameters"] = [
        {
            "name": path,
            "value": (
                f"{{DLV - {resolve_datalayer_field_path(contract.datalayer_root, path)}}}"
            ),
        }
        for path in contract.required_field_paths
    ]
    return HealFixAction(
        action_type="gtm_tag",
        priority=20,
        payload=payload,
        rationale=f"GA4 event tag '{contract.datalayer_event_name}'.",
    )


def _action_gtm_trigger(ctx: ResolveContext) -> HealFixAction:
    contract = ctx.expected_contract
    payload = build_fix_payload(contract, ctx.element_context)
    payload["trigger_type"] = contract.event_trigger_type
    payload["event_name"] = contract.datalayer_event_name
    return HealFixAction(
        action_type="gtm_trigger",
        priority=18,
        payload=payload,
        rationale=f"GTM trigger on '{contract.datalayer_event_name}' ({contract.event_trigger_type}).",
    )


def _action_aep_rule(ctx: ResolveContext) -> HealFixAction:
    """Resolve an AEP Web SDK fix via the recipe bridge.

    Reachable only when AEP heal is enabled (see ``_aep_heal_enabled``). Bridges the generic
    ``(interaction_filter_key, gap_code)`` into a concrete AEP recipe payload that is also a 1:1
    drop-in fix for ``aep_heal_setup.run_aep_heal_fix`` (the Phase-3 deploy adapter). Raises
    ``HealResolutionBlocked`` when no recipe resolves.
    """
    from core.heal.aep.plan import aep_fix_action_payload  # lazy: avoid import cycle

    scenario_hint = (
        (ctx.registry_profile or {}).get("scenario_id")
        or (ctx.element_context or {}).get("scenario_id")
        or getattr(ctx.expected_contract, "scenario_id", None)
    )
    payload = aep_fix_action_payload(
        ctx.interaction_filter_key,
        ctx.gap_code.value,
        correlation_id=ctx.correlation_id,
        scenario_id=scenario_hint,
    )
    if payload is None:
        raise HealResolutionBlocked(
            f"No AEP Web SDK heal recipe for interaction "
            f"'{ctx.interaction_filter_key}' (gap '{ctx.gap_code.value}')."
        )
    return HealFixAction(
        action_type="aep_rule",
        priority=20,
        payload=payload,
        rationale=f"AEP Web SDK heal: {payload.get('issue', ctx.interaction_filter_key)}",
        requires_site_change=False,
    )


_PLATFORM_ACTION_BUILDERS: Dict[str, Callable[[ResolveContext], HealFixAction]] = {
    "classify_only": _action_classify_only,
    "datalayer_snippet": _action_datalayer_snippet,
    "launch_rule": _action_launch_rule,
    "launch_send_beacon": _action_launch_send_beacon,
    "launch_data_element": _action_launch_data_element,
    "gtm_tag": _action_gtm_tag,
    "gtm_trigger": _action_gtm_trigger,
    "aep_rule": _action_aep_rule,
}


# ---------------------------------------------------------------------------
# Gap → action set tables. Resolver is data-driven here (Dynamic Fix Guide §5).
# ---------------------------------------------------------------------------


# Common gap template keys (used by both platforms).
_GAP_KEY_MISSING_TRACKING = "missing_tracking"
_GAP_KEY_MISSING_DATALAYER = "missing_datalayer"
_GAP_KEY_WRONG_EVENT = "wrong_event"
_GAP_KEY_WRONG_BEACON_TYPE = "wrong_beacon_type"
_GAP_KEY_MISSING_FIELD = "missing_field"
_GAP_KEY_DUPLICATE_TRACKING = "duplicate_tracking"


# Launch-specific action sequences (ordered by priority ASC, then deploy order).
_LAUNCH_GAP_PLAN: Dict[GapCode, List[str]] = {
    GapCode.MISSING_TRACKING: [
        "datalayer_snippet",         # site-side helper (manual)
        "launch_data_element",
        "launch_rule",
        "launch_send_beacon",
    ],
    GapCode.MISSING_DATALAYER: [
        "datalayer_snippet",
        "launch_rule",
    ],
    GapCode.WRONG_EVENT: [
        "launch_rule",               # fix rule event condition
    ],
    GapCode.WRONG_BEACON_TYPE: [
        "launch_send_beacon",        # flip beacon type (link/page/other)
    ],
    GapCode.EXIT_LINK: [
        # Choice A: add intentional custom link (lnk_o); leave auto exit (lnk_e) alone.
        "launch_send_beacon",
    ],
    GapCode.MISSING_FIELD: [
        "launch_data_element",
        "launch_rule",
    ],
    GapCode.DUPLICATE_TRACKING: [
        "launch_rule",               # single-fire guard
    ],
    GapCode.UNCLASSIFIED_ELEMENT: [
        "classify_only",
    ],
    GapCode.NO_BLUEPRINT: [
        "classify_only",
    ],
}


_GTM_GAP_PLAN: Dict[GapCode, List[str]] = {
    GapCode.MISSING_TRACKING: [
        "datalayer_snippet",
        "gtm_trigger",
        "gtm_tag",
    ],
    GapCode.MISSING_DATALAYER: [
        "datalayer_snippet",
        "gtm_trigger",
    ],
    GapCode.WRONG_EVENT: [
        "gtm_tag",
    ],
    GapCode.WRONG_BEACON_TYPE: [
        # GA4 is event-based — no beacon_type concept.
    ],
    GapCode.EXIT_LINK: [
        "datalayer_snippet",
        "gtm_trigger",
        "gtm_tag",
    ],
    GapCode.MISSING_FIELD: [
        "gtm_tag",
    ],
    GapCode.DUPLICATE_TRACKING: [
        "gtm_tag",
    ],
    GapCode.UNCLASSIFIED_ELEMENT: ["classify_only"],
    GapCode.NO_BLUEPRINT: ["classify_only"],
}


# ---------------------------------------------------------------------------
# Public orchestrator — ``resolve_heal_actions``.
# ---------------------------------------------------------------------------


def _actions_for_platform(platform: Platform) -> Dict[GapCode, List[str]]:
    if platform is Platform.AEP:
        return {
            code: ["aep_rule"] for code in GapCode
            if code not in (GapCode.UNCLASSIFIED_ELEMENT, GapCode.NO_BLUEPRINT)
        } | {
            GapCode.UNCLASSIFIED_ELEMENT: ["classify_only"],
            GapCode.NO_BLUEPRINT: ["classify_only"],
        }
    if platform is Platform.GTM:
        return _GTM_GAP_PLAN
    return _LAUNCH_GAP_PLAN


def _aep_heal_enabled() -> bool:
    """AEP heal feature gate (default OFF — AEP ships dark).

    Read at call-time via a lazy import (matching ``aep_client``/``tags_client``) so env and
    test monkeypatch take effect without re-import. With the flag OFF the resolver still raises
    ``AEPNotSupported`` (existing behavior); set ``AEP_HEAL_ENABLED=true`` to route AEP rows
    through the normal resolve path and emit real ``aep_rule`` actions. Tests patch either this
    symbol or ``env_defaults.env_aep_heal_enabled``.
    """
    from env_defaults import env_aep_heal_enabled

    return env_aep_heal_enabled()


def _raise_if_blocked(
    gap_code: GapCode,
    interaction_filter_key: Optional[str],
    platform: Platform,
) -> None:
    if platform is Platform.AEP and not _aep_heal_enabled():
        raise AEPNotSupported(
            "AEP heal is out of MVP scope. See Dynamic Fix Guide §AEP-SCOPE."
        )
    # Flag ON (or non-AEP): honour the universal block guards (null key / no_blueprint /
    # unclassified) exactly like LAUNCH/GTM.
    reason = is_heal_blocked(gap_code, interaction_filter_key)
    if reason:
        raise HealResolutionBlocked(reason)


def resolve_heal_actions(ctx: ResolveContext) -> List[HealFixAction]:
    """Public entry point. Returns ``HealFixAction``s ordered by priority ASC.

    Raises ``HealResolutionBlocked`` or ``AEPNotSupported`` per contract.
    """
    if not isinstance(ctx.gap_code, GapCode):
        # Be liberal in accept (string from callers / JSON) but verify.
        ctx = ResolveContext(
            interaction_filter_key=ctx.interaction_filter_key,
            gap_code=GapCode(str(ctx.gap_code.value if hasattr(ctx.gap_code, "value") else ctx.gap_code)),
            expected_contract=ctx.expected_contract,
            platform=ctx.platform,
            element_context=ctx.element_context,
            registry_profile=ctx.registry_profile,
            correlation_id=ctx.correlation_id,
        )

    _raise_if_blocked(ctx.gap_code, ctx.interaction_filter_key, ctx.platform)

    plan = _actions_for_platform(ctx.platform)
    action_types = plan.get(ctx.gap_code, [])
    if not action_types:
        return []

    correlation_id = ctx.correlation_id or new_correlation_id()

    actions: List[HealFixAction] = []
    for action_type in action_types:
        builder = _PLATFORM_ACTION_BUILDERS.get(action_type)
        if builder is None:
            continue
        action = builder(ctx)
        if ctx.platform is Platform.GTM and action_type == "gtm_tag" and correlation_id:
            action.payload["correlation_eVar"] = {
                "name": "heal_correlation",
                "value": correlation_id,
            }
        action.rollback_token = _new_rollback_token(action)
        action.payload["correlation_id"] = correlation_id
        actions.append(action)
    return actions


# ---------------------------------------------------------------------------
# Rollback hook (Dynamic Fix Guide §Phase 6).
# ---------------------------------------------------------------------------


_ROLLBACK_HANDLERS: Dict[str, Callable[[HealFixAction], bool]] = {}


def register_rollback_handler(action_type: str, handler: Callable[[HealFixAction], bool]) -> None:
    """Register a platform-side rollback handler.

    Handlers return ``True`` on success. Called by orchestrator failure path.
    """
    _ROLLBACK_HANDLERS[action_type] = handler


def has_registered_rollback_handlers() -> bool:
    """True when at least one mid-deploy rollback handler is registered (tests)."""
    return bool(_ROLLBACK_HANDLERS)


def rollback(action: HealFixAction) -> bool:
    """Best-effort rollback. Returns ``True`` if a handler ran successfully."""
    handler = _ROLLBACK_HANDLERS.get(action.action_type)
    if handler is None:
        return False
    try:
        return bool(handler(action))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Health score delta — Dynamic Fix Guide §SCORE-DELTA / Plan §12.4.
# ---------------------------------------------------------------------------


SEVERITY_WEIGHTS: Dict[GapCode, int] = {
    GapCode.MISSING_TRACKING: 5,
    GapCode.MISSING_DATALAYER: 4,
    GapCode.WRONG_BEACON_TYPE: 3,
    GapCode.EXIT_LINK: 3,
    GapCode.WRONG_EVENT: 3,
    GapCode.MISSING_FIELD: 2,
    GapCode.DUPLICATE_TRACKING: 2,
    GapCode.UNCLASSIFIED_ELEMENT: 0,
    GapCode.NO_BLUEPRINT: 0,
}
REGRESSION_PENALTY_MULTIPLIER = 1.5


def severity_weight(gap_code: GapCode) -> int:
    return SEVERITY_WEIGHTS.get(gap_code, 0)


# ---------------------------------------------------------------------------
# Re-exports and module lint (avoid type collisions on import).
# ---------------------------------------------------------------------------


__all__ = [
    "Platform",
    "GapCode",
    "HealFixAction",
    "ResolveContext",
    "HealResolutionBlocked",
    "AEPNotSupported",
    "FIX_ACTION_TYPES",
    "decide_beacon_type",
    "is_heal_blocked",
    "build_fix_payload",
    "build_datalayer_push_statement",
    "new_correlation_id",
    "resolve_heal_actions",
    "rollback",
    "register_rollback_handler",
    "has_registered_rollback_handlers",
    "severity_weight",
    "REGRESSION_PENALTY_MULTIPLIER",
    "SEVERITY_WEIGHTS",
    "STATUS_FAILURE",
]
