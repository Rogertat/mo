"""Duplicate-risk preflight for Adobe Launch Auto Heal injection (P2-REQ-004).

Before an interaction row may enter ``inject`` mode, this preflight inspects:

- observed data-layer pushes captured for the selected audit row;
- existing Launch rules listening for the same data-layer event;
- existing Core Click / custom-code rules with an overlapping selector;
- other heal intents in the same deployment batch.

Rows with unresolved findings do not pass; ``decide_trigger_mode`` then blocks
injection with ``duplicate_risk_preflight_required`` unless the caller supplies
an explicit high-risk override.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.platform.launch.rule_components import (
    classify_rule_components_trigger_mode,
)


def _row_event_name(row: Dict[str, Any]) -> str:
    contract = row.get("expected_contract")
    if isinstance(contract, dict):
        event = str(contract.get("datalayer_event_name") or "").strip()
        if event:
            return event
    return str(row.get("event_datalayer_name") or "").strip()


def _row_selector(row: Dict[str, Any]) -> str:
    """Resolve the same CSS scope Auto Heal stamps on Launch Core Click rules.

    Family keys (phone / WhatsApp / click-to-top) must use
    ``resolve_element_selector_for_heal`` so two intents that share an event
    name but target different href families are not flagged as
    ``batch_duplicate_intent``.
    """
    from core.heal.launch.core.contract_bridge import element_context_from_heal_row
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

    element = element_context_from_heal_row(row)
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    if not filter_key:
        contract = row.get("expected_contract")
        if isinstance(contract, dict):
            filter_key = str(contract.get("interaction_filter_key") or "").strip().lower()
    return resolve_element_selector_for_heal(filter_key, element)


def _row_key(row: Dict[str, Any]) -> str:
    for field in ("row_key", "storage_key", "scenario_id"):
        value = str(row.get(field) or "").strip()
        if value:
            return value
    return ""


def _observed_push_findings(row: Dict[str, Any], event_name: str) -> List[Dict[str, Any]]:
    from core.contract.goal_generator_from_observed import _read_observed_candidates

    if not event_name:
        return []
    findings: List[Dict[str, Any]] = []
    for candidate in _read_observed_candidates(row):
        payload = candidate.get("payload")
        if not isinstance(payload, dict):
            payload = candidate
        observed_event = str(payload.get("event") or "").strip()
        if observed_event and observed_event.lower() == event_name.lower():
            findings.append(
                {
                    "code": "observed_site_push",
                    "detail": (
                        f"The site already pushed event '{observed_event}' for this "
                        "interaction; injection would duplicate it."
                    ),
                }
            )
            break
    return findings


def _existing_rule_findings(
    event_name: str,
    selector: str,
    existing_rules: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    for rule in existing_rules:
        if not isinstance(rule, dict):
            continue
        rule_name = str(rule.get("name") or rule.get("rule_name") or "").strip()
        components = rule.get("components")
        if not isinstance(components, list):
            components = []
        classification = classify_rule_components_trigger_mode(components)
        existing_event = str(classification.get("event_key") or "").strip()
        existing_selector = str(classification.get("element_selector") or "").strip()
        if (
            classification["trigger_mode"] == "listen"
            and event_name
            and existing_event.lower() == event_name.lower()
        ):
            findings.append(
                {
                    "code": "existing_listen_rule",
                    "rule_name": rule_name,
                    "detail": (
                        f"Launch rule '{rule_name}' already listens for "
                        f"event '{existing_event}'."
                    ),
                }
            )
        if (
            classification["trigger_mode"] == "inject"
            and selector
            and existing_selector
            and existing_selector == selector
        ):
            findings.append(
                {
                    "code": "existing_inject_rule_selector_overlap",
                    "rule_name": rule_name,
                    "detail": (
                        f"Launch rule '{rule_name}' already injects a push for "
                        f"selector '{existing_selector}'."
                    ),
                }
            )
    return findings


def _batch_findings(
    row_index: int,
    event_name: str,
    selector: str,
    batch: List[Tuple[str, str, str]],
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    for other_index, (other_key, other_event, other_selector) in enumerate(batch):
        if other_index >= row_index:
            break
        if not event_name or other_event.lower() != event_name.lower():
            continue
        if selector and other_selector and selector != other_selector:
            continue
        findings.append(
            {
                "code": "batch_duplicate_intent",
                "row_key": other_key,
                "detail": (
                    f"Another heal intent in this batch ('{other_key}') targets the "
                    f"same event '{event_name}'"
                    + (f" and selector '{selector}'." if selector else ".")
                ),
            }
        )
        break
    return findings


def run_duplicate_risk_preflight(
    heal_rows: List[Dict[str, Any]],
    *,
    existing_rules: Optional[List[Dict[str, Any]]] = None,
    high_risk_override: bool = False,
) -> Dict[str, Any]:
    """Run the P2-REQ-004 preflight and stamp results onto each heal row.

    Returns ``{"passed", "rows", "stamped_rows", "existing_rules_checked",
    "high_risk_override"}``. ``stamped_rows`` are copies of the input rows with
    ``duplicate_risk_preflight`` attached for the trigger-mode decision engine.
    """
    rules = existing_rules if isinstance(existing_rules, list) else []
    batch: List[Tuple[str, str, str]] = [
        (_row_key(row), _row_event_name(row), _row_selector(row))
        for row in heal_rows
        if isinstance(row, dict)
    ]

    row_results: Dict[str, Any] = {}
    stamped_rows: List[Dict[str, Any]] = []
    all_passed = True

    row_index = 0
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        event_name = _row_event_name(row)
        selector = _row_selector(row)
        findings: List[Dict[str, Any]] = []
        findings.extend(_observed_push_findings(row, event_name))
        findings.extend(_existing_rule_findings(event_name, selector, rules))
        findings.extend(_batch_findings(row_index, event_name, selector, batch))

        passed = not findings or high_risk_override
        result = {
            "passed": passed,
            "findings": findings,
            "high_risk_override": bool(high_risk_override and findings),
            "existing_rules_checked": bool(rules),
        }
        key = _row_key(row) or f"row_{row_index}"
        row_results[key] = result
        all_passed = all_passed and passed

        stamped = dict(row)
        stamped["duplicate_risk_preflight"] = result
        stamped_rows.append(stamped)
        row_index += 1

    return {
        "passed": all_passed,
        "rows": row_results,
        "stamped_rows": stamped_rows,
        "existing_rules_checked": bool(rules),
        "high_risk_override": bool(high_risk_override),
    }


# User-facing copy for blocked trigger modes (deploy 409 + heal UI).
TRIGGER_MODE_BLOCKER_MESSAGES = {
    "event_name_not_approved": (
        "Inject blocked: save Define Goals with a datalayer_event_name for this "
        "interaction and confirm the contract. Blueprint auto-select alone cannot "
        "approve inject (P2-REQ-002)."
    ),
    "data_layer_namespace_unknown": (
        "Inject blocked: data layer namespace is unknown. Confirm Define Goals "
        "so Auto Heal can push into adobeDataLayer (or the site namespace)."
    ),
    "payload_contract_incomplete": (
        "Inject blocked: the tracking contract is missing datalayer_root or "
        "required field paths."
    ),
    "selector_not_approved": (
        "Inject blocked: the CSS selector is not unique enough to scope a Core "
        "Click rule. Prefer a unique id or data-adobe-id on the element."
    ),
    "duplicate_risk_preflight_required": (
        "Inject blocked: duplicate-risk preflight found an overlapping rule or "
        "batch intent. Resolve the conflict or supply an explicit override."
    ),
    "injection_requires_missing_tracking": (
        "Inject blocked: this gap code is not injectable. Fix the site push or "
        "select a missing_tracking / missing_datalayer / exit_link row."
    ),
    "site_observed_injection_conflict": (
        "Inject blocked: the site already pushes this event. Use listen mode "
        "instead of inject."
    ),
    "ambiguous_observed_pushes": (
        "Inject blocked: observed data-layer pushes for this row are ambiguous."
    ),
    "trigger_mode_decision_missing": (
        "Inject blocked: Auto Heal could not compute a trigger-mode decision for "
        "the selected interaction (missing contract). Confirm Define Goals and retry."
    ),
}


def trigger_mode_blocker_message(reason: Any) -> str:
    """Return a stable user-facing message for a trigger_mode_reason code."""
    key = str(reason or "").strip().lower()
    return TRIGGER_MODE_BLOCKER_MESSAGES.get(
        key,
        (
            "Auto Heal blocked this interaction: trigger mode requirements are "
            "not met (missing event approval, selector, or contradictory evidence)."
        ),
    )


def _decision_from_meta(
    *,
    metric_name: str = "",
    scenario_id: Any = None,
    mode: str,
    reason: Any = None,
    contract_source: Any = None,
    trigger_mode_inputs: Any = None,
) -> Dict[str, Any]:
    decision = {
        "metric_name": str(metric_name or ""),
        "scenario_id": scenario_id,
        "trigger_mode": mode,
        "trigger_mode_reason": reason,
        "contract_source": contract_source,
        "trigger_mode_inputs": trigger_mode_inputs,
    }
    if mode == "blocked":
        decision["message"] = trigger_mode_blocker_message(reason)
    return decision


def _decisions_from_goals(goals: List[Any]) -> List[Dict[str, Any]]:
    decisions: List[Dict[str, Any]] = []
    for goal in goals or []:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    meta = (
                        metric.get("metadata")
                        if isinstance(metric.get("metadata"), dict)
                        else {}
                    )
                    mode = str(meta.get("trigger_mode") or "").strip().lower()
                    if not mode:
                        continue
                    decisions.append(
                        _decision_from_meta(
                            metric_name=str(metric.get("metric_name") or ""),
                            scenario_id=meta.get("scenario_id"),
                            mode=mode,
                            reason=meta.get("trigger_mode_reason"),
                            contract_source=meta.get("contract_source"),
                            trigger_mode_inputs=meta.get("trigger_mode_inputs"),
                        )
                    )
    return decisions


def _decisions_from_heal_rows(heal_rows: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Recompute trigger-mode decisions from heal rows (fail-closed safety net).

    Metric metadata can be dropped during collapse / client scoping. Re-running
    ``decide_trigger_mode`` on the selected rows ensures blocked inject cannot
    silently publish a Click rule without push code.
    """
    if not heal_rows:
        return []

    from core.heal.launch.core.contract_bridge import (
        element_context_from_heal_row,
        ensure_expected_contract_on_heal_row,
        ensure_heal_row_inject_prerequisites,
        read_expected_contract,
    )
    from core.heal.launch.core.trigger_mode import decide_trigger_mode

    decisions: List[Dict[str, Any]] = []
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        row = ensure_expected_contract_on_heal_row(row)
        row = ensure_heal_row_inject_prerequisites(row)
        contract = read_expected_contract(row)
        if contract is None:
            # Raw prescription may lack interaction_filter_key; still decide from
            # a repaired TrackingContract-shaped payload when possible.
            raw = row.get("expected_contract")
            if isinstance(raw, dict) and str(raw.get("datalayer_event_name") or "").strip():
                from core.contract.generator import TrackingContract
                from core.contract.provenance import normalize_provenance

                contract = TrackingContract(
                    interaction_filter_key=str(
                        row.get("interaction_filter_key")
                        or raw.get("interaction_filter_key")
                        or ""
                    ).strip()
                    or "button_click",
                    platform=str(raw.get("platform") or "adobe_launch"),
                    expected_datalayer_push=dict(raw.get("expected_datalayer_push") or {}),
                    datalayer_event_name=str(raw.get("datalayer_event_name") or ""),
                    datalayer_root=str(raw.get("datalayer_root") or ""),
                    event_trigger_type=str(raw.get("event_trigger_type") or ""),
                    beacon_type=raw.get("beacon_type"),
                    dimension_mappings=list(raw.get("dimension_mappings") or []),
                    required_field_paths=list(raw.get("required_field_paths") or []),
                    scenario_id=raw.get("scenario_id") or row.get("scenario_id"),
                    provenance=normalize_provenance(raw.get("provenance")),
                )
            else:
                continue
        element = element_context_from_heal_row(row)
        decision = decide_trigger_mode(row, contract, element)
        mode = str(decision.get("trigger_mode") or "").strip().lower()
        if not mode:
            continue
        decisions.append(
            _decision_from_meta(
                metric_name="",
                scenario_id=row.get("scenario_id"),
                mode=mode,
                reason=decision.get("trigger_mode_reason"),
                contract_source=decision.get("contract_source"),
                trigger_mode_inputs=decision.get("trigger_mode_inputs"),
            )
        )
    return decisions


def collect_trigger_mode_decisions(
    goals: List[Any],
    heal_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Collect trigger-mode decisions from scoped metrics and heal rows (P2-REQ-006)."""
    goal_decisions = _decisions_from_goals(goals)
    row_decisions = _decisions_from_heal_rows(heal_rows)

    # Row-level recomputation is authoritative per scenario so blocked inject
    # cannot be missed when metric metadata was dropped during collapse.
    merged: Dict[str, Dict[str, Any]] = {}
    anonymous: List[Dict[str, Any]] = []
    for index, decision in enumerate(goal_decisions):
        sid = str(decision.get("scenario_id") or "").strip()
        if sid:
            merged[sid] = decision
        else:
            anonymous.append(decision)
    for decision in row_decisions:
        sid = str(decision.get("scenario_id") or "").strip()
        if sid:
            merged[sid] = decision
        else:
            anonymous.append(decision)

    decisions = anonymous + list(merged.values())
    blockers = [
        d for d in decisions if str(d.get("trigger_mode") or "").lower() == "blocked"
    ]
    has_rows = bool(heal_rows)
    return {
        "decisions": decisions,
        "blockers": blockers,
        "publish_authorized": not blockers,
        "not_applicable": not has_rows and not goal_decisions,
    }


__all__ = [
    "TRIGGER_MODE_BLOCKER_MESSAGES",
    "collect_trigger_mode_decisions",
    "run_duplicate_risk_preflight",
    "trigger_mode_blocker_message",
]
