"""Explicit trigger-mode decisions for Adobe Launch Auto Heal rules."""

from __future__ import annotations

from typing import Any, Dict, Optional

from core.contract.generator import TrackingContract
from core.contract.provenance import normalize_provenance
from core.heal.launch.core.launch_rule_scope import (
    element_selector_is_weak,
    is_family_scoped_filter_key,
    resolve_element_selector_for_heal,
)

TRIGGER_MODE_LISTEN = "listen"
TRIGGER_MODE_INJECT = "inject"
TRIGGER_MODE_BLOCKED = "blocked"
TRIGGER_MODES = frozenset(
    {TRIGGER_MODE_LISTEN, TRIGGER_MODE_INJECT, TRIGGER_MODE_BLOCKED}
)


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

    if row.get("observed_pushes_ambiguous") is True:
        reason = "ambiguous_observed_pushes"
    elif gap_code != "missing_tracking":
        reason = "injection_requires_missing_tracking"
    elif not approved_event:
        reason = "event_name_not_approved"
    elif not namespace:
        reason = "data_layer_namespace_unknown"
    elif not contract.datalayer_root or not contract.required_field_paths:
        reason = "payload_contract_incomplete"
    elif not selector_approved:
        reason = "selector_not_approved"
    elif not duplicate_preflight_passed:
        reason = "duplicate_risk_preflight_required"
    else:
        return {
            "trigger_mode": TRIGGER_MODE_INJECT,
            "trigger_mode_reason": "approved_missing_tracking_injection",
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
    "TRIGGER_MODE_BLOCKED",
    "TRIGGER_MODE_INJECT",
    "TRIGGER_MODE_LISTEN",
    "TRIGGER_MODES",
    "decide_trigger_mode",
]
