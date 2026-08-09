"""Instance-agnostic Define Goals metric specs and heal row matching."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Set

from core.heal.launch.core.scenario_registry import (
    _path_roots_match_interaction,
    derive_interaction_type,
    derive_metric_interaction_type,
    form_phase_trigger_types_map,
    interaction_filter_key_for_scenario,
    interaction_trigger_types_map,
    is_form_tracking_scenario_id,
    launch_infrastructure_scenario_ids,
    parse_form_tracking_scenario,
)
from core.platform.launch.trigger_types import (
    PAGELOAD_CANONICAL,
    canonicalize_trigger_type,
)


LABEL_AUDIT_PRESCRIPTION = "Audit Prescription"

EVENT_NAME_KEYS = ("datalayer_event_name", "event_datalayer_event_name")

# Path-root hints for infrastructure audit scenarios (instance-agnostic).
INFRASTRUCTURE_SCENARIO_PREFERRED_PATH_ROOTS: Dict[str, Set[str]] = {
    "adobe_page_view": {"page"},
    "pagename_detection": {"page"},
    "adobe_analytics_beacons": {"page"},
    "aep_page_view": {"page"},
    "adobe_analytics_js": {"page"},
}
INFRASTRUCTURE_SCENARIO_DISFAVORED_PATH_ROOTS: Dict[str, Set[str]] = {
    "pagename_detection": {"form"},
    "rsid_detection": {"form"},
    "adobe_analytics_js": {"form"},
}

DATA_LAYER_PATH_KEYS = (
    "datalayer_path",
    "data_layer_path",
    "datalayer_paths",
    "data_layer_paths",
)


def _read_data_layer_paths(node: Any) -> List[str]:
    if not isinstance(node, dict):
        return []
    paths: List[str] = []
    for key in DATA_LAYER_PATH_KEYS:
        raw = node.get(key)
        if isinstance(raw, str):
            trimmed = raw.strip()
            if trimmed:
                paths.append(trimmed)
            continue
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, str):
                    trimmed = entry.strip()
                    if trimmed:
                        paths.append(trimmed)
    return paths


def _read_datalayer_event_name(*nodes: Any) -> str:
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for key in EVENT_NAME_KEYS:
            value = node.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _normalize_trigger_type(value: Any) -> Optional[str]:
    return canonicalize_trigger_type(value)


def _metric_events(metric: Dict[str, Any]) -> List[Dict[str, Any]]:
    events = metric.get("events") or []
    return [event for event in events if isinstance(event, dict)]


def build_metric_spec(
    metric: Dict[str, Any],
    *,
    goal_name: str = "",
    kpi_category_name: str = "",
    kpi_name: str = "",
    dimension_specs: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    metric_name = str(metric.get("metric_name") or metric.get("name") or "").strip()
    if not metric_name:
        return None

    events = _metric_events(metric)
    event_paths: List[str] = []
    trigger_types: Set[str] = set()
    for event in events:
        event_paths.extend(_read_data_layer_paths(event))
        canonical = _normalize_trigger_type(event.get("event_trigger_type"))
        if canonical:
            trigger_types.add(canonical)

    dimension_paths: List[str] = []
    if dimension_specs:
        for dimension in dimension_specs:
            dimension_paths.extend(dimension.get("datalayer_paths") or [])

    event_name = _read_datalayer_event_name(metric, *events)
    metric_id = int(metric.get("metric_id") or 0)
    selection_key = (
        f"id:{metric_id}"
        if metric_id > 0
        else f"name:{kpi_name}::{metric_name}"
    )

    return {
        "goal_name": goal_name,
        "kpi_category_name": kpi_category_name,
        "kpi_name": kpi_name,
        "metric_id": metric_id,
        "metric_name": metric_name,
        "selection_key": selection_key,
        "event_name": event_name,
        "event_paths": event_paths + dimension_paths,
        "trigger_types": trigger_types,
        "has_pageload_trigger": PAGELOAD_CANONICAL in trigger_types,
        "metric": metric,
    }


def list_metric_specs_from_goals(goals: List[Any]) -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = []
    if not isinstance(goals, list):
        return specs

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        goal_name = str(goal.get("goal_name") or goal.get("name") or "")
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            kpi_category_name = str(
                category.get("kpi_category_name") or category.get("name") or ""
            )
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                dimension_specs: List[Dict[str, Any]] = []
                for dimension in kpi.get("dimensions") or []:
                    if not isinstance(dimension, dict):
                        continue
                    dim_name = str(
                        dimension.get("dimension_name") or dimension.get("name") or ""
                    ).strip()
                    paths: List[str] = []
                    for evar in dimension.get("evars") or []:
                        if isinstance(evar, dict):
                            paths.extend(_read_data_layer_paths(evar))
                    dimension_specs.append({"name": dim_name, "datalayer_paths": paths})

                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    spec = build_metric_spec(
                        metric,
                        goal_name=goal_name,
                        kpi_category_name=kpi_category_name,
                        kpi_name=kpi_name,
                        dimension_specs=dimension_specs,
                    )
                    if spec:
                        specs.append(spec)
    return specs


def _metric_matches_form_phase(spec: Dict[str, Any], phase_key: str) -> bool:
    allowed = form_phase_trigger_types_map().get(phase_key)
    if not allowed:
        return True
    return bool(spec.get("trigger_types") and spec["trigger_types"].intersection(allowed))


def heal_row_matches_metric(spec: Dict[str, Any], row: Dict[str, Any]) -> bool:
    """Match audit heal rows to Define Goals metrics using scenario + trigger metadata."""
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    if not scenario_id:
        return False

    if scenario_id in launch_infrastructure_scenario_ids():
        # 404 infrastructure must not bind to CTA/campaign pageload metrics.
        if scenario_id in {"page404_error_tagging", "404_tracking"}:
            roots = _collect_path_roots_from_spec(spec)
            if roots & {"internalcampaign", "clickinteraction", "form"}:
                return False
        return bool(spec.get("has_pageload_trigger"))

    if is_form_tracking_scenario_id(scenario_id):
        parsed = parse_form_tracking_scenario(scenario_id)
        if not parsed:
            return False
        return _metric_matches_form_phase(spec, str(parsed["phase_key"]))

    auth_filter_keys = {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
    auth_scenario_ids = {
        "login_tracking",
        "signup_tracking",
        "password_toggle_tracking",
        "otp_verification_tracking",
        "forgot_password_tracking",
        "social_login_tracking",
    }
    input_filter_keys = {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
    input_scenario_ids = {
        "text_input_tracking",
        "checkbox_selection_tracking",
        "radio_button_selection_tracking",
        "date_picker_tracking",
        "file_upload_tracking",
        "otp_input_tracking",
        "input_tracking",
    }
    filter_key = _row_filter_key(row)
    category = str(row.get("category") or "").strip().lower()
    is_auth = (
        filter_key in auth_filter_keys
        or scenario_id in auth_scenario_ids
        or "authentication" in category
    )
    is_input = (
        filter_key in input_filter_keys
        or scenario_id in input_scenario_ids
        or category in {"input", "input interactions"}
    )

    interaction = derive_interaction_type(row)
    metric_interaction = derive_metric_interaction_type(spec)
    roots = _collect_path_roots_from_spec(spec)
    trigger_types = spec.get("trigger_types") or set()

    # Auth family: Authentication→Form rows also match Launch clickInteraction (Click)
    # and GTM form_id click metrics.
    if is_auth and "click" in trigger_types:
        if metric_interaction in {"Form", "Click"} or (
            roots
            and (
                _path_roots_match_interaction(roots, "Form")
                or _path_roots_match_interaction(roots, "Click")
            )
        ):
            return True

    # Input family: Input→Form rows match Form metrics with change/focus triggers.
    if is_input and trigger_types.intersection({"change", "focus", "blur", "submit"}):
        if metric_interaction == "Form" or (
            roots and _path_roots_match_interaction(roots, "Form")
        ):
            return True

    if interaction != metric_interaction:
        return False

    if roots and _path_roots_match_interaction(roots, interaction):
        return True

    allowed_triggers = interaction_trigger_types_map().get(interaction, set())
    if not allowed_triggers:
        return False
    return bool(trigger_types.intersection(allowed_triggers))


def _collect_path_roots_from_spec(spec: Dict[str, Any]) -> Set[str]:
    roots: Set[str] = set()
    for path in spec.get("event_paths") or []:
        root = str(path).split(".", 1)[0].strip().lower()
        if root:
            roots.add(root)
    return roots


def _collect_metric_event_path_roots(spec: Dict[str, Any]) -> Set[str]:
    """Path roots from metric events only (exclude KPI-wide dimension paths)."""
    metric = spec.get("metric") or {}
    roots: Set[str] = set()
    for event in _metric_events(metric):
        for path in _read_data_layer_paths(event):
            root = str(path).split(".", 1)[0].strip().lower()
            if root:
                roots.add(root)
    return roots


def _row_filter_key(row: Dict[str, Any]) -> str:
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    if not filter_key:
        filter_key = interaction_filter_key_for_scenario(str(row.get("scenario_id") or ""))
    return filter_key


def _metric_metadata_field(metric: Dict[str, Any], field: str) -> str:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    return str(meta.get(field) or "").strip().lower()


def _expected_labels_for_heal_row(row: Dict[str, Any]) -> Set[str]:
    """Labels from interaction_filter_key / scenario registry (e.g. Click to Phone)."""
    from core.contract.goal_generator import FILTER_KEY_LABELS

    labels: Set[str] = set()
    filter_key = _row_filter_key(row)
    if filter_key:
        label = FILTER_KEY_LABELS.get(filter_key) or filter_key.replace("_", " ").title()
        if label:
            labels.add(label)
    return labels


def _heal_metric_match_score(spec: Dict[str, Any], row: Dict[str, Any]) -> Optional[int]:
    """Rank heal metric candidates; higher score wins. None means not a candidate."""
    if not heal_row_matches_metric(spec, row):
        return None

    score = 0
    row_interaction = derive_interaction_type(row)
    metric_interaction = derive_metric_interaction_type(spec)

    if str(spec.get("event_name") or "").strip():
        score += 10

    if row_interaction == metric_interaction:
        score += 100

    roots = _collect_metric_event_path_roots(spec)
    if roots and _path_roots_match_interaction(roots, row_interaction):
        score += 50

    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    expected_labels = _expected_labels_for_heal_row(row)
    kpi_name = str(spec.get("kpi_name") or "").strip()
    metric_name = str(spec.get("metric_name") or "").strip()
    row_filter_key = _row_filter_key(row)
    metric = spec.get("metric") or {}
    metric_filter_key = _metric_interaction_filter_key(metric)
    metric_scenario_id = _metric_metadata_field(metric, "scenario_id")

    if row_filter_key and metric_filter_key:
        if row_filter_key == metric_filter_key:
            score += 500
        else:
            return None

    if scenario_id and metric_scenario_id:
        if scenario_id == metric_scenario_id:
            score += 500
        else:
            return None

    # Phone / WhatsApp / click-to-top must never heal via the catch-all CTA Clicks metric.
    if expected_labels or row_filter_key in {
        "click_phone",
        "click_whatsapp",
        "click_to_top",
    }:
        if kpi_name in expected_labels or metric_name in expected_labels:
            score += 500
        elif metric_name == "CTA Clicks" or kpi_name == "Internal Campaign Click":
            return None

    if scenario_id in launch_infrastructure_scenario_ids():
        if row_interaction == metric_interaction:
            score += 200

    roots = _collect_metric_event_path_roots(spec)
    preferred = INFRASTRUCTURE_SCENARIO_PREFERRED_PATH_ROOTS.get(scenario_id)
    if preferred and roots.intersection(preferred):
        score += 300
    disfavored = INFRASTRUCTURE_SCENARIO_DISFAVORED_PATH_ROOTS.get(scenario_id)
    if disfavored and roots.intersection(disfavored) and not (preferred and roots.intersection(preferred)):
        score -= 400

    return score


def find_matching_metric_for_row(
    specs: List[Dict[str, Any]],
    row: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    ranked: List[tuple[int, int, Dict[str, Any]]] = []
    for spec in specs:
        score = _heal_metric_match_score(spec, row)
        if score is None:
            continue
        metric_id = int(spec.get("metric_id") or 0)
        ranked.append((score, metric_id, spec))

    if not ranked:
        return None

    ranked.sort(key=lambda item: (-item[0], item[1]))
    # Reject weak catch-all matches (e.g. only CTA Clicks left after penalties).
    if ranked[0][0] < 0:
        return None
    return ranked[0][2]


def collect_allowed_metric_keys(
    goals: List[Any],
    heal_rows: List[Dict[str, Any]],
    *,
    deploy_all_goals: bool = False,
) -> Set[str]:
    """Return stable keys for metrics allowed in this heal selection."""
    specs = list_metric_specs_from_goals(goals)
    if deploy_all_goals:
        return {str(spec.get("selection_key") or "") for spec in specs if spec.get("selection_key")}

    if not heal_rows:
        return set()

    allowed: Set[str] = set()
    seen_metric_names: Set[str] = set()
    for row in heal_rows:
        matched = find_matching_metric_for_row(specs, row)
        key = str((matched or {}).get("selection_key") or "")
        metric_name = str((matched or {}).get("metric_name") or "").strip().lower()
        if not key:
            continue
        if metric_name and metric_name in seen_metric_names:
            continue
        allowed.add(key)
        if metric_name:
            seen_metric_names.add(metric_name)
    return allowed


def collect_pageload_metric_selection_keys(goals: List[Any]) -> Set[str]:
    """Return selection keys for pageload metrics that can drive infrastructure heals."""
    keys: Set[str] = set()
    for spec in list_metric_specs_from_goals(goals):
        if not spec.get("has_pageload_trigger"):
            continue
        if not str(spec.get("event_name") or "").strip():
            continue
        key = str(spec.get("selection_key") or "")
        if key:
            keys.add(key)
    return keys


def collect_allowed_metric_ids(
    goals: List[Any],
    heal_rows: List[Dict[str, Any]],
    *,
    deploy_all_goals: bool = False,
) -> Set[int]:
    keys = collect_allowed_metric_keys(goals, heal_rows, deploy_all_goals=deploy_all_goals)
    ids: Set[int] = set()
    for spec in list_metric_specs_from_goals(goals):
        if str(spec.get("selection_key") or "") in keys:
            metric_id = int(spec.get("metric_id") or 0)
            if metric_id > 0:
                ids.add(metric_id)
    return ids


def prune_goals_to_metric_ids(goals: List[Any], allowed_metric_ids: Set[int]) -> List[Dict[str, Any]]:
    return prune_goals_to_selection_keys(
        goals,
        {f"id:{metric_id}" for metric_id in allowed_metric_ids if metric_id > 0},
    )


def _metric_selection_key(metric: Dict[str, Any], kpi_name: str) -> str:
    metric_id = int(metric.get("metric_id") or 0)
    metric_name = str(metric.get("metric_name") or metric.get("name") or "").strip()
    if metric_id > 0:
        return f"id:{metric_id}"
    return f"name:{kpi_name}::{metric_name}"


def _collect_paths_from_metrics(metrics: List[Dict[str, Any]]) -> Set[str]:
    paths: Set[str] = set()
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        for event in _metric_events(metric):
            for path in _read_data_layer_paths(event):
                paths.add(path)
    return paths


def _dimension_paths(dimension: Dict[str, Any]) -> Set[str]:
    paths: Set[str] = set()
    if not isinstance(dimension, dict):
        return paths
    for evar in dimension.get("evars") or []:
        if isinstance(evar, dict):
            paths.update(_read_data_layer_paths(evar))
    return paths


def prune_dimensions_for_metrics(
    kpi: Dict[str, Any],
    metrics: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Keep only dimensions whose eVar paths are referenced by the selected metrics."""
    needed_paths = _collect_paths_from_metrics(metrics)
    dimensions = [d for d in (kpi.get("dimensions") or []) if isinstance(d, dict)]
    if not needed_paths:
        return dimensions

    pruned: List[Dict[str, Any]] = []
    for dimension in dimensions:
        if _dimension_paths(dimension).intersection(needed_paths):
            pruned.append(dimension)
    return pruned


def prune_goals_to_selection_keys(
    goals: List[Any],
    allowed_keys: Set[str],
) -> List[Dict[str, Any]]:
    if not allowed_keys:
        return []

    pruned_goals: List[Dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        kpi_categories: List[Dict[str, Any]] = []
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            kpis: List[Dict[str, Any]] = []
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                metrics = [
                    metric
                    for metric in (kpi.get("metrics") or [])
                    if isinstance(metric, dict)
                    and _metric_selection_key(metric, kpi_name) in allowed_keys
                ]
                if not metrics:
                    continue
                pruned_dimensions = prune_dimensions_for_metrics(kpi, metrics)
                kpis.append({**kpi, "metrics": metrics, "dimensions": pruned_dimensions})
            if not kpis:
                continue
            kpi_categories.append({**category, "kpis": kpis})
        if not kpi_categories:
            continue
        pruned_goals.append({**goal, "kpi_categories": kpi_categories})
    return pruned_goals


def count_metrics_in_goals(goals: List[Any]) -> int:
    count = 0
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                count += len([m for m in (kpi.get("metrics") or []) if isinstance(m, dict)])
    return count


def count_deployable_rules(goals: List[Any]) -> int:
    """Count Launch rules that extract_rules would create (one per metric event)."""
    count = 0
    for goal in goals:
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
                    count += len(_metric_events(metric))
    return count


def count_heal_ready_rules(goals: List[Any]) -> int:
    """Count rules that have an explicit datalayer_event_name (required to fire)."""
    count = 0
    for spec in list_metric_specs_from_goals(goals if isinstance(goals, list) else []):
        if not str(spec.get("event_name") or "").strip():
            continue
        metric = spec.get("metric") or {}
        count += len(_metric_events(metric))
    return count


def _metric_interaction_filter_key(metric: Dict[str, Any]) -> str:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    return str(meta.get("interaction_filter_key") or "").strip().lower()


def prune_metrics_conflicting_with_prescriptive_contracts(
    goals: List[Any],
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Drop metrics whose event disagrees with a heal row's expected contract."""
    from core.heal.launch.core.contract_bridge import read_expected_contract

    expected_by_filter: Dict[str, str] = {}
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        contract = read_expected_contract(row)
        if contract is None:
            continue
        filter_key = str(contract.interaction_filter_key or "").strip().lower()
        event_name = str(contract.datalayer_event_name or "").strip().lower()
        if filter_key and event_name:
            expected_by_filter[filter_key] = event_name

    if not expected_by_filter or not isinstance(goals, list):
        return goals if isinstance(goals, list) else []

    pruned = copy.deepcopy(goals)
    for goal in pruned:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kept: List[Dict[str, Any]] = []
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    filter_key = _metric_interaction_filter_key(metric)
                    expected_event = expected_by_filter.get(filter_key)
                    if not expected_event:
                        kept.append(metric)
                        continue
                    actual_event = _read_datalayer_event_name(
                        metric,
                        *_metric_events(metric),
                    ).strip().lower()
                    if actual_event == expected_event:
                        kept.append(metric)
                kpi["metrics"] = kept
    return pruned


def _metric_contract_dedupe_key(metric: Dict[str, Any]) -> tuple[str, str]:
    event_name = _read_datalayer_event_name(metric, *_metric_events(metric)).lower()
    return _metric_interaction_filter_key(metric), event_name


def _metric_element_selector(metric: Dict[str, Any]) -> str:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    return str(meta.get("element_selector") or "").strip()


def collapse_metric_to_primary_event(metric: Dict[str, Any]) -> Dict[str, Any]:
    """Keep a single deployable event per metric (heal creates one Launch rule per metric)."""
    events = _metric_events(metric)
    if len(events) <= 1:
        return metric

    result = copy.deepcopy(metric)
    preferred_name = _read_datalayer_event_name(metric, *events)
    chosen = next(
        (
            event
            for event in events
            if str(event.get("datalayer_event_name") or "").strip() == preferred_name
        ),
        events[0],
    )
    result["events"] = [copy.deepcopy(chosen)]
    return result


def dedupe_metrics_by_contract_key(metrics: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collapse duplicate metrics while preserving independently scoped elements."""
    deduped: List[Dict[str, Any]] = []
    seen: Set[tuple[str, str, str]] = set()
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        contract_key = _metric_contract_dedupe_key(metric)
        key = (*contract_key, _metric_element_selector(metric))
        if contract_key != ("", "") and key in seen:
            continue
        if contract_key != ("", ""):
            seen.add(key)
        deduped.append(metric)
    return deduped


def _metric_heal_priority_score(metric: Dict[str, Any]) -> int:
    """Higher score wins when duplicate heal metrics are collapsed."""
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    source = str(meta.get("source") or "").strip().lower()
    source_scores = {
        "blueprint_generated": 300,
        "observed_datalayer": 100,
    }
    score = source_scores.get(source, 200)
    if meta.get("heal_condition_source"):
        score += 50
    if meta.get("element_selector"):
        score += 25
    if int(metric.get("metric_id") or 0) > 0:
        score += 20
    if _read_datalayer_event_name(metric, *_metric_events(metric)):
        score += 10
    return score


def _pick_preferred_heal_metric(
    existing: Dict[str, Any],
    candidate: Dict[str, Any],
) -> Dict[str, Any]:
    if _metric_heal_priority_score(candidate) > _metric_heal_priority_score(existing):
        return copy.deepcopy(candidate)
    return existing


def _metrics_share_heal_collapse_bucket(
    left: Dict[str, Any],
    right: Dict[str, Any],
) -> bool:
    """True when two metrics should deploy as a single Launch rule."""
    left_fk, left_ev = _metric_contract_dedupe_key(left)
    right_fk, right_ev = _metric_contract_dedupe_key(right)
    left_selector = _metric_element_selector(left)
    right_selector = _metric_element_selector(right)

    # Distinct non-empty selectors are sibling elements → separate rules.
    # A selector-less copy next to a scoped one is incomplete evidence (e.g.
    # observed merge after contract stamp), not a sibling — collapse them so
    # the scoped+conditioned metric wins and unscoped listen rules are not
    # published (false-positive beacons on every clickInteraction).
    if left_selector and right_selector and left_selector != right_selector:
        return False

    if left_fk and left_fk == right_fk:
        if not left_ev or not right_ev:
            return True
        return left_ev == right_ev

    left_name = str(left.get("metric_name") or "").strip().lower()
    right_name = str(right.get("metric_name") or "").strip().lower()
    return bool(left_name and left_name == right_name)


def _collapse_metrics_across_goals(
    metrics: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Keep one metric per heal collapse bucket, preferring blueprint/saved over observed."""
    collapsed: List[Dict[str, Any]] = []
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        normalized = collapse_metric_to_primary_event(metric)
        merged = False
        for index, existing in enumerate(collapsed):
            if not _metrics_share_heal_collapse_bucket(existing, normalized):
                continue
            collapsed[index] = _pick_preferred_heal_metric(existing, normalized)
            merged = True
            break
        if not merged:
            collapsed.append(copy.deepcopy(normalized))
    return collapsed


def _find_or_create_goal_slot(
    goals: List[Dict[str, Any]],
    *,
    goal_name: str,
    category_name: str,
    kpi_name: str,
) -> Dict[str, Any]:
    """Return the KPI dict to receive metrics (creates goal/category/kpi as needed)."""
    if not goals:
        goals.append({"goal_name": goal_name, "kpi_categories": []})

    goal = goals[0]
    if goal_name and not str(goal.get("goal_name") or "").strip():
        goal["goal_name"] = goal_name

    categories = goal.setdefault("kpi_categories", [])
    category = next(
        (
            item
            for item in categories
            if isinstance(item, dict)
            and str(item.get("kpi_category_name") or item.get("name") or "").strip()
            == category_name
        ),
        None,
    )
    if category is None:
        category = {"kpi_category_name": category_name, "kpis": []}
        categories.append(category)

    kpis = category.setdefault("kpis", [])
    kpi = next(
        (
            item
            for item in kpis
            if isinstance(item, dict)
            and str(item.get("kpi_name") or item.get("name") or "").strip() == kpi_name
        ),
        None,
    )
    if kpi is None:
        kpi = {"kpi_name": kpi_name, "metrics": [], "dimensions": []}
        kpis.append(kpi)
    return kpi


def upsert_metrics_into_goals(
    goals: List[Dict[str, Any]],
    *,
    category_name: str,
    kpi_name: str,
    metrics: List[Dict[str, Any]],
    dimensions: Optional[List[Dict[str, Any]]] = None,
    goal_name: str = LABEL_AUDIT_PRESCRIPTION,
) -> List[Dict[str, Any]]:
    """
    Merge metrics into the first goal's category/KPI instead of appending duplicate goals.

    When a metric matches an existing collapse bucket, keep the higher-priority copy.
    """
    if not metrics:
        return goals

    kpi = _find_or_create_goal_slot(
        goals,
        goal_name=goal_name,
        category_name=category_name,
        kpi_name=kpi_name,
    )
    existing_metrics = [
        metric for metric in (kpi.get("metrics") or []) if isinstance(metric, dict)
    ]
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        normalized = collapse_metric_to_primary_event(copy.deepcopy(metric))
        replaced = False
        for index, existing in enumerate(existing_metrics):
            if not _metrics_share_heal_collapse_bucket(existing, normalized):
                continue
            existing_metrics[index] = _pick_preferred_heal_metric(existing, normalized)
            replaced = True
            break
        if not replaced:
            existing_metrics.append(normalized)

    kpi["metrics"] = _collapse_metrics_across_goals(existing_metrics)
    if dimensions:
        merged_dimensions = [
            dimension
            for dimension in (kpi.get("dimensions") or [])
            if isinstance(dimension, dict)
        ]
        seen_names = {
            str(dimension.get("dimension_name") or dimension.get("name") or "").strip().lower()
            for dimension in merged_dimensions
        }
        for dimension in dimensions:
            if not isinstance(dimension, dict):
                continue
            name = str(dimension.get("dimension_name") or dimension.get("name") or "").strip().lower()
            if name and name in seen_names:
                continue
            if name:
                seen_names.add(name)
            merged_dimensions.append(copy.deepcopy(dimension))
        kpi["dimensions"] = merged_dimensions
    kpi["dimensions"] = prune_dimensions_for_metrics(kpi, kpi.get("metrics") or [])
    return goals


def collapse_goals_for_heal_deploy(
    goals: List[Any],
    *,
    deploy_all_goals: bool = False,
) -> List[Dict[str, Any]]:
    """
    One Launch rule per heal metric: collapse multi-event metrics, dedupe within KPIs,
    then merge duplicate metrics across separate goals (e.g. five Click to Phone goals).
    """
    if deploy_all_goals or not isinstance(goals, list):
        return goals if isinstance(goals, list) else []

    entries: List[Dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        goal_name = str(goal.get("goal_name") or goal.get("name") or LABEL_AUDIT_PRESCRIPTION)
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            category_name = str(
                category.get("kpi_category_name") or category.get("name") or "Button / CTA"
            )
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                dimensions = [
                    dimension
                    for dimension in (kpi.get("dimensions") or [])
                    if isinstance(dimension, dict)
                ]
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    entries.append(
                        {
                            "goal_name": goal_name,
                            "category_name": category_name,
                            "kpi_name": kpi_name,
                            "metric": metric,
                            "dimensions": dimensions,
                        }
                    )

    if not entries:
        return []

    collapsed_metrics = _collapse_metrics_across_goals(
        [entry["metric"] for entry in entries]
    )

    rebuilt: List[Dict[str, Any]] = []
    for metric in collapsed_metrics:
        matching_entries = [
            entry
            for entry in entries
            if _metrics_share_heal_collapse_bucket(entry["metric"], metric)
        ]
        if not matching_entries:
            continue
        best_entry = max(
            matching_entries,
            key=lambda entry: _metric_heal_priority_score(entry["metric"]),
        )
        upsert_metrics_into_goals(
            rebuilt,
            goal_name=str(best_entry.get("goal_name") or LABEL_AUDIT_PRESCRIPTION),
            category_name=str(best_entry.get("category_name") or "Button / CTA"),
            kpi_name=str(
                best_entry.get("kpi_name") or str(metric.get("metric_name") or "Interaction")
            ),
            metrics=[metric],
            dimensions=list(best_entry.get("dimensions") or []),
        )
    return rebuilt
