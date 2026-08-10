"""Explicit trigger-mode decisions for Adobe Launch Auto Heal rules."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.contract.generator import TrackingContract
from core.contract.provenance import normalize_provenance
from core.heal.launch.core.launch_rule_scope import (
    element_selector_is_weak,
    is_family_scoped_filter_key,
    resolve_element_selector_for_heal,
)

from core.contract.data_layer_globals import (
    NAMESPACE_ADOBE_DATA_LAYER,
    default_namespace_for_platform,
)

TRIGGER_MODE_LISTEN = "listen"
TRIGGER_MODE_INJECT = "inject"
TRIGGER_MODE_BLOCKED = "blocked"
TRIGGER_MODES = frozenset(
    {TRIGGER_MODE_LISTEN, TRIGGER_MODE_INJECT, TRIGGER_MODE_BLOCKED}
)

# Choice A — additive custom link (lnk_o) heal. Automatic exit-link (lnk_e) is
# left alone; we deploy a new Core Click → push → Set Variables → Send Beacon
# rule. ``missing_datalayer`` is included because intentional tracking is still
# absent (same additive beacon outcome).
INJECTABLE_GAP_CODES = frozenset(
    {
        "missing_tracking",
        "missing_datalayer",
        "exit_link",
    }
)

# Inject push source fallback when provenance omitted a namespace.
DEFAULT_INJECT_DATA_LAYER_NAMESPACE = NAMESPACE_ADOBE_DATA_LAYER


def stamp_trigger_mode_approvals_on_heal_rows(
    rows: List[Dict[str, Any]],
    define_goal_specs: List[Dict[str, Any]],
    *,
    define_goals_contract_confirmed: bool = False,
) -> List[Dict[str, Any]]:
    """Stamp P2 inject decision inputs derived from Define Goals.

    Audit prescription rows carry ``expected_contract`` but not
    ``event_name_approved`` / ``data_layer_namespace``. Without those fields,
    ``decide_trigger_mode`` blocks Choice A inject as ``event_name_not_approved``
    even when Define Goals already authorizes the event (and provenance
    publish already passed via ``define_goals_confirmed``).

    Approval prefers a matched Define Goals metric with an event name. When no
    metric matches, Auto Heal confirmation plus a prescription
    ``datalayer_event_name`` on the row is enough (CDP dropdown/selection).
    Confirmation is still required — blueprint event names alone do not
    auto-approve (P2-REQ-002).
    """
    from core.heal.launch.core.metrics_matcher import find_matching_metric_for_row

    if not rows:
        return []
    confirmed = bool(define_goals_contract_confirmed)
    specs = define_goal_specs if isinstance(define_goal_specs, list) else []
    stamped_rows: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        stamped = dict(row)
        if stamped.get("event_name_approved") is True and str(
            stamped.get("data_layer_namespace") or ""
        ).strip():
            stamped_rows.append(stamped)
            continue

        contract = stamped.get("expected_contract")
        contract = contract if isinstance(contract, dict) else {}
        contract_event = str(contract.get("datalayer_event_name") or "").strip()
        matched = find_matching_metric_for_row(specs, stamped) if specs else None
        matched_event = str((matched or {}).get("event_name") or "").strip()

        event_approved = bool(
            confirmed
            and matched is not None
            and matched_event
            and (
                not contract_event
                or matched_event.lower() == contract_event.lower()
            )
        )
        # Auto Heal without a matched Define Goals metric still needs inject
        # approval when the operator confirmed and the heal row already carries
        # a prescription/blueprint event (CDP dropdown / selection).
        if not event_approved and confirmed and contract_event and matched is None:
            event_approved = True
        if event_approved:
            stamped["event_name_approved"] = True
            if not str(stamped.get("data_layer_namespace") or "").strip():
                stamped["data_layer_namespace"] = default_namespace_for_platform(
                    stamped.get("platform") or contract.get("platform")
                )
        stamped_rows.append(stamped)
    return stamped_rows


def _contract_source(row: Dict[str, Any], contract: TrackingContract) -> str:
    row_provenance = row.get("contract_provenance")
    provenance = (
        row_provenance
        if isinstance(row_provenance, dict)
        else contract.provenance
    )
    return str((provenance or {}).get("contract_source") or "").strip().lower()


def _verified_site_observed(
    row: Dict[str, Any],
    contract: TrackingContract,
) -> bool:
    row_provenance = row.get("contract_provenance")
    provenance = (
        row_provenance
        if isinstance(row_provenance, dict)
        else contract.provenance
    )
    normalized = normalize_provenance(provenance)
    return bool(
        normalized.get("contract_source") == "site_observed"
        and normalized.get("publish_authorized")
    )


def _site_push_matches_contract_event(
    row: Dict[str, Any],
    contract: TrackingContract,
) -> bool:
    """True when the row's captured pushes already contain the contract event.

    Decision-matrix row 1: a matching site push forces listen mode even when
    the provenance record is not fully verifiable (legacy evidence without
    namespace / capture-window fields). Injection would duplicate the push.
    """
    event_name = str(contract.datalayer_event_name or "").strip().lower()
    if not event_name:
        return False
    from core.contract.goal_generator_from_observed import _read_observed_candidates

    for candidate in _read_observed_candidates(row):
        payload = candidate.get("payload")
        if not isinstance(payload, dict):
            payload = candidate
        observed_event = str(payload.get("event") or "").strip().lower()
        if observed_event and observed_event == event_name:
            return True
    return False


def _is_page_load_interaction(
    filter_key: str,
    contract: TrackingContract,
) -> bool:
    """True for page-load / infrastructure heals (no Core Click selector)."""
    key = str(filter_key or "").strip().lower()
    if key in {"page_load", "pageload", "page_view", "pageview"}:
        return True
    if str(contract.beacon_type or "").strip().lower() == "page":
        return True
    from core.platform.launch.trigger_types import (
        PAGELOAD_CANONICAL,
        canonicalize_trigger_type,
    )

    return canonicalize_trigger_type(contract.event_trigger_type) == PAGELOAD_CANONICAL


_SCROLL_FILTER_KEYS = frozenset(
    {
        "scroll",
        "scroll_depth",
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
    }
)


def _is_scroll_interaction(
    filter_key: str,
    contract: TrackingContract,
) -> bool:
    """True for page-level scroll depth heals (no Core Click CSS selector)."""
    key = str(filter_key or "").strip().lower()
    if key in _SCROLL_FILTER_KEYS or "scroll" in key:
        return True
    from core.platform.launch.trigger_types import canonicalize_trigger_type

    return canonicalize_trigger_type(contract.event_trigger_type) == "scroll"


def is_scroll_interaction(
    filter_key: str = "",
    contract: Optional[TrackingContract] = None,
    *,
    trigger_type: str = "",
) -> bool:
    """Public helper: page-level scroll heals (viewport / body, not Core Click)."""
    key = str(filter_key or "").strip().lower()
    if key in _SCROLL_FILTER_KEYS or "scroll" in key:
        return True
    if contract is not None:
        return _is_scroll_interaction(key, contract)
    from core.platform.launch.trigger_types import canonicalize_trigger_type

    return canonicalize_trigger_type(trigger_type) == "scroll"


def decide_trigger_mode(
    row: Dict[str, Any],
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply the Phase 2 decision matrix to one heal interaction."""
    element = element or {}
    filter_key = str(
        row.get("interaction_filter_key")
        or contract.interaction_filter_key
        or ""
    ).strip().lower()
    gap_code = str(row.get("gap_code") or "").strip().lower()
    source = _contract_source(row, contract)
    requested_mode = str(row.get("trigger_mode") or "").strip().lower()
    selector = resolve_element_selector_for_heal(filter_key, element)
    selector_approved = bool(
        selector
        and (
            is_family_scoped_filter_key(filter_key)
            or not element_selector_is_weak(element)
        )
    )
    provenance = (
        row.get("contract_provenance")
        if isinstance(row.get("contract_provenance"), dict)
        else contract.provenance
    ) or {}
    namespace = str(
        provenance.get("data_layer_namespace")
        or row.get("data_layer_namespace")
        or ""
    ).strip()
    duplicate_preflight = row.get("duplicate_risk_preflight")
    duplicate_preflight_passed = (
        isinstance(duplicate_preflight, dict)
        and duplicate_preflight.get("passed") is True
    )
    approved_event = bool(
        contract.datalayer_event_name
        and (
            source in {"approved_injected", "define_goals"}
            or row.get("event_name_approved") is True
        )
    )
    site_push_matches_event = (
        row.get("observed_pushes_ambiguous") is not True
        and _site_push_matches_contract_event(row, contract)
    )
    inputs = {
        "gap_code": gap_code or None,
        "contract_source": source or None,
        "site_observed_verified": _verified_site_observed(row, contract),
        "site_push_matches_event": site_push_matches_event,
        "event_name_approved": approved_event,
        "data_layer_namespace_known": bool(namespace),
        "payload_root_known": bool(contract.datalayer_root),
        "required_fields_known": bool(contract.required_field_paths),
        "selector_approved": selector_approved,
        "duplicate_risk_preflight_passed": duplicate_preflight_passed,
        "requested_mode": requested_mode or None,
    }

    if inputs["site_observed_verified"] or site_push_matches_event:
        if requested_mode == TRIGGER_MODE_INJECT:
            return {
                "trigger_mode": TRIGGER_MODE_BLOCKED,
                "trigger_mode_reason": "site_observed_injection_conflict",
                "contract_source": source,
                "trigger_mode_inputs": inputs,
            }
        return {
            "trigger_mode": TRIGGER_MODE_LISTEN,
            "trigger_mode_reason": "site_observed_push",
            "contract_source": source,
            "trigger_mode_inputs": inputs,
        }

    # Page-load / infrastructure heals deploy Library Loaded / data-layer listen
    # rules. They never use Core Click inject, so CSS selector approval does not
    # apply (CDP page-load rows often have only ``{engine: nodriver_cdp}``).
    if _is_page_load_interaction(filter_key, contract):
        if row.get("observed_pushes_ambiguous") is True:
            reason = "ambiguous_observed_pushes"
        elif not approved_event:
            reason = "event_name_not_approved"
        elif not namespace:
            reason = "data_layer_namespace_unknown"
        elif not contract.datalayer_event_name:
            reason = "payload_contract_incomplete"
        elif requested_mode == TRIGGER_MODE_INJECT:
            reason = "site_observed_injection_conflict"
        else:
            return {
                "trigger_mode": TRIGGER_MODE_LISTEN,
                "trigger_mode_reason": "approved_page_load_listen",
                "contract_source": source,
                "trigger_mode_inputs": inputs,
            }
        return {
            "trigger_mode": TRIGGER_MODE_BLOCKED,
            "trigger_mode_reason": reason,
            "contract_source": source or "legacy_unverified",
            "trigger_mode_inputs": inputs,
        }

    # Scroll depth is page-level (viewport / body). CSS selector approval used for
    # Core Click inject does not apply — CDP stamps ``body`` which is not a
    # uniqueness-scoped click selector.
    scroll_interaction = _is_scroll_interaction(filter_key, contract)

    if row.get("observed_pushes_ambiguous") is True:
        reason = "ambiguous_observed_pushes"
    elif gap_code not in INJECTABLE_GAP_CODES:
        reason = "injection_requires_missing_tracking"
    elif not approved_event:
        reason = "event_name_not_approved"
    elif not namespace:
        reason = "data_layer_namespace_unknown"
    elif not contract.datalayer_root or not contract.required_field_paths:
        reason = "payload_contract_incomplete"
    elif not selector_approved and not scroll_interaction:
        reason = "selector_not_approved"
    elif not duplicate_preflight_passed:
        reason = "duplicate_risk_preflight_required"
    else:
        # Choice A: new scoped rule fires intentional custom link (lnk_o).
        # Exit-link auto beacons (lnk_e) are not removed or overridden.
        if gap_code == "exit_link":
            inject_reason = "approved_direct_beacon_injection"
        elif gap_code == "missing_datalayer":
            inject_reason = "approved_missing_datalayer_injection"
        else:
            inject_reason = "approved_missing_tracking_injection"
        return {
            "trigger_mode": TRIGGER_MODE_INJECT,
            "trigger_mode_reason": inject_reason,
            "contract_source": source,
            "trigger_mode_inputs": inputs,
        }

    return {
        "trigger_mode": TRIGGER_MODE_BLOCKED,
        "trigger_mode_reason": reason,
        "contract_source": source or "legacy_unverified",
        "trigger_mode_inputs": inputs,
    }


__all__ = [
    "DEFAULT_INJECT_DATA_LAYER_NAMESPACE",
    "INJECTABLE_GAP_CODES",
    "TRIGGER_MODE_BLOCKED",
    "TRIGGER_MODE_INJECT",
    "TRIGGER_MODE_LISTEN",
    "TRIGGER_MODES",
    "decide_trigger_mode",
    "is_scroll_interaction",
    "stamp_trigger_mode_approvals_on_heal_rows",
]
