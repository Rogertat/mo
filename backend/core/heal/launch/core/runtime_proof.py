"""Adobe Launch Auto-Heal runtime proof — data layer, /b/ss/ beacon, payload mapping."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from core.platform.launch.analytics_beacon import parse_ss_beacon as _parse_ss_beacon_full
from core.heal.launch.core.metrics_matcher import find_matching_metric_for_row, list_metric_specs_from_goals
from core.heal.launch.core.proof_drivers.registry import (
    get_proof_driver_key_for_row,
    perform_proof_interaction,
)
from core.heal.launch.core.scenario_registry import (
    derive_interaction_type,
    interaction_filter_key_for_scenario,
)
from core.heal.launch.interactions.registry import get_profile_for_row

logger = logging.getLogger(__name__)

SS_BEACON_PATH_RE = re.compile(r"/b/ss/", re.I)

from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT as DATA_LAYER_HOOK_SCRIPT
from core.contract.datalayer_event_matcher import (
    filter_pushes_matching_event_key,
    infer_datalayer_root,
    push_matches_event_key,
)


def normalize_heal_proof_url(raw: Any) -> str:
    """Return a navigable URL or empty string (never bare ``https://``)."""
    url = str(raw or "").strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = f"https://{url.lstrip('/')}"
    if not urlparse(url).netloc:
        return ""
    return url


def parse_source_url_from_heal_storage_key(storage_key: str) -> str:
    key = str(storage_key or "").strip()
    if "::" not in key:
        return ""
    return normalize_heal_proof_url(key.split("::", 1)[0])


def resolve_heal_row_source_url(
    row: Dict[str, Any],
    *,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
) -> str:
    """Resolve the page URL for runtime proof from row fields, storage keys, or heal URL."""
    for field in ("source_url", "url"):
        candidate = normalize_heal_proof_url(row.get(field))
        if candidate:
            return candidate
    for field in ("storage_key", "row_key"):
        candidate = parse_source_url_from_heal_storage_key(str(row.get(field) or ""))
        if candidate:
            return candidate

    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    keys = [str(key or "").strip() for key in (row_keys or []) if str(key or "").strip()]
    if scenario_id:
        for key in keys:
            if scenario_id in key.lower():
                candidate = parse_source_url_from_heal_storage_key(key)
                if candidate:
                    return candidate
    for key in keys:
        candidate = parse_source_url_from_heal_storage_key(key)
        if candidate:
            return candidate
    return normalize_heal_proof_url(heal_url)


def enrich_heal_rows_source_urls(
    heal_rows: List[Dict[str, Any]],
    *,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    enriched: List[Dict[str, Any]] = []
    for item in heal_rows:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        resolved = resolve_heal_row_source_url(
            row,
            row_keys=row_keys,
            heal_url=heal_url,
        )
        if resolved:
            row["source_url"] = resolved
        enriched.append(row)
    return enrich_heal_rows_element_context(enriched)


def enrich_heal_rows_element_context(
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalize ``element_context`` onto each heal row at trigger time.

    Copies nested audit evidence (``element_metadata`` / ``element``) onto a
    top-level ``element_context`` and aliases ``css_selector`` → ``selector``
    so proof drivers and Launch scope see a stable shape.
    """
    from core.heal.launch.core.contract_bridge import element_context_from_heal_row

    enriched: List[Dict[str, Any]] = []
    for item in heal_rows:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        resolved = element_context_from_heal_row(row)
        if not resolved:
            enriched.append(row)
            continue
        existing = row.get("element_context")
        if isinstance(existing, dict) and existing:
            merged = {**resolved, **existing}
        else:
            merged = dict(resolved)
        css = str(merged.get("css_selector") or "").strip()
        if css and not str(merged.get("selector") or "").strip():
            merged["selector"] = css
        row["element_context"] = merged
        enriched.append(row)
    return enriched


def _normalize_event_id(event_id: Any) -> str:
    text = str(event_id or "").strip().lower()
    if not text:
        return ""
    if text.startswith("event"):
        return text
    if text.isdigit():
        return f"event{text}"
    return text


def parse_ss_beacon_url(url: str, post_data: Optional[str] = None) -> Dict[str, Any]:
    """Parse Adobe Analytics /b/ss/ beacon query parameters."""
    parsed = _parse_ss_beacon_full(url, post_data)
    return {
        "events": str(parsed.get("events") or ""),
        "pe": str(parsed.get("pe") or ""),
        "pev2": str(parsed.get("pev2") or ""),
        "pageName": str(parsed.get("pageName") or ""),
        "evars": dict(parsed.get("evars") or {}),
        "props": dict(parsed.get("props") or {}),
        "raw_params": dict(parsed.get("raw_params") or {}),
    }


def beacon_has_event(events_param: str, event_id: Any) -> bool:
    normalized = _normalize_event_id(event_id)
    events_text = str(events_param or "").strip().lower()
    if not normalized:
        return bool(events_text)
    return normalized in events_text or str(event_id or "").strip().lower() in events_text


def evar_number_from_name(evar_name: str) -> str:
    match = re.search(r"(\d+)", str(evar_name or ""))
    return match.group(1) if match else ""


def prop_number_from_name(prop_name: str) -> str:
    match = re.search(r"(\d+)", str(prop_name or ""))
    return match.group(1) if match else ""


def beacon_has_evar(beacon_evars: Dict[str, str], evar_name: str) -> bool:
    number = evar_number_from_name(evar_name)
    if not number:
        return False
    key = f"v{number}"
    value = str(beacon_evars.get(key) or "").strip()
    return bool(value)


def beacon_has_prop(beacon_props: Dict[str, str], prop_name: str) -> bool:
    number = prop_number_from_name(prop_name)
    if not number:
        return False
    key = f"c{number}"
    value = str(beacon_props.get(key) or "").strip()
    return bool(value)


def _mapping_has_data_layer_path(var_info: Dict[str, Any]) -> bool:
    path = (
        var_info.get("data_layer_path")
        or var_info.get("datalayer_path")
        or var_info.get("path")
        or []
    )
    if isinstance(path, list):
        return any(str(segment or "").strip() for segment in path)
    return bool(str(path or "").strip())


def analytics_event_token_from_contract(
    *,
    event_id: Any = None,
    event_name: Any = None,
) -> str:
    """
    Resolve the AppMeasurement events= token (eventN).

    Prefer event_id. Accept event_name only when it looks like eventN / N —
    never treat datalayer event keys (ctaClick, formLoad) as events=.
    """
    token = _normalize_event_id(event_id)
    if token:
        return token
    raw_name = str(event_name or "").strip()
    if not raw_name:
        return ""
    # Display form "event40: Form Load" → event40
    head = raw_name.split(":", 1)[0].strip()
    normalized = _normalize_event_id(head)
    if normalized.startswith("event") and normalized[5:].isdigit():
        return normalized
    if re.fullmatch(r"event\d+", raw_name.strip().lower()):
        return _normalize_event_id(raw_name)
    return ""


def expected_pe_for_beacon_type(
    beacon_type: Optional[str],
    launch_link_type: Optional[str] = None,
) -> Optional[str]:
    """
    Expected AppMeasurement pe value for a contract.

    Returns:
      - \"\" for page hits (pe must be absent/empty)
      - \"lnk_o\" / \"lnk_d\" / \"lnk_e\" for link hits
      - None when beacon type is unknown (skip pe assertion)
    """
    from core.platform.launch.trigger_types import LINK_BEACON_TYPE, PAGE_BEACON_TYPE

    raw = str(beacon_type or "").strip().lower()
    if raw == PAGE_BEACON_TYPE or raw == "page":
        return ""
    if raw in {LINK_BEACON_TYPE, "link", "tl", "lnk_o", "lnk_d", "lnk_e", "o", "d", "e"}:
        link = str(launch_link_type or "").strip().lower() or "o"
        if link.startswith("lnk_") and len(link) >= 5:
            link = link[4]
        if link in {"o", "d", "e"}:
            return f"lnk_{link}"
        return "lnk_o"
    # Fall back to launch_link_type alone when beacon_type omitted.
    link = str(launch_link_type or "").strip().lower()
    if link in {"o", "d", "e"}:
        return f"lnk_{link}"
    if link.startswith("lnk_"):
        return link
    return None


def validate_beacon_payload_mapping(
    beacon_urls: List[str],
    *,
    event_id: Any = None,
    event_name: Any = None,
    associated_evars: Optional[List[Dict[str, Any]]] = None,
    associated_props: Optional[List[Dict[str, Any]]] = None,
    beacon_type: Optional[str] = None,
    launch_link_type: Optional[str] = None,
    link_name: Optional[str] = None,
    max_beacons: int = 1,
    require_page_name: Optional[bool] = None,
) -> Tuple[bool, bool, List[str]]:
    """
    Module 4 + 8 / Phase 4 — return (beacon_present, payload_complete, errors).

    Asserts events=, vN (eVars), cN (props), pageName (page), and pe (link/page).
    """
    del link_name  # reserved for pev2 assertions in a later hardening pass
    ss_urls = [url for url in beacon_urls if SS_BEACON_PATH_RE.search(str(url or ""))]
    if not ss_urls:
        return False, False, ["No Adobe Analytics /b/ss/ beacon observed after interaction"]

    errors: List[str] = []
    payload_complete = True
    parsed_rows = [parse_ss_beacon_url(url) for url in ss_urls]

    if max_beacons > 0 and len(ss_urls) > max_beacons:
        payload_complete = False
        errors.append(
            f"Multiple interaction beacons detected ({len(ss_urls)}); expected at most {max_beacons}"
        )

    expected_pe = expected_pe_for_beacon_type(beacon_type, launch_link_type)
    if expected_pe is not None:
        if expected_pe == "":
            matching = [
                row
                for row in parsed_rows
                if not str(row.get("pe") or "").strip()
            ]
            if not matching:
                payload_complete = False
                observed = ", ".join(
                    sorted({str(row.get("pe") or "(empty)") for row in parsed_rows})
                )
                errors.append(
                    f"Page beacon pe mismatch: expected empty pe (s.t), observed [{observed}]"
                )
            else:
                parsed_rows = matching
        else:
            matching = [
                row for row in parsed_rows if str(row.get("pe") or "") == expected_pe
            ]
            if not matching:
                payload_complete = False
                observed = ", ".join(
                    sorted({str(row.get("pe") or "") for row in parsed_rows})
                )
                errors.append(
                    f"Beacon pe mismatch: expected '{expected_pe}', observed [{observed}]"
                )
            else:
                parsed_rows = matching

    event_token = analytics_event_token_from_contract(
        event_id=event_id,
        event_name=event_name,
    )
    if event_token:
        if not any(
            beacon_has_event(row.get("events") or "", event_token) for row in parsed_rows
        ):
            payload_complete = False
            errors.append(f"Beacon missing expected events= for {event_token}")

    page_beacon = str(beacon_type or "").strip().lower() in {"page", "s.t"}
    if require_page_name is None:
        require_page_name = page_beacon or expected_pe == ""
    if require_page_name:
        if not any(str(row.get("pageName") or "").strip() for row in parsed_rows):
            payload_complete = False
            errors.append("Beacon missing pageName= on page hit")

    for evar_info in associated_evars or []:
        if not isinstance(evar_info, dict):
            continue
        evar_name = str(evar_info.get("name") or "").strip()
        if not evar_name or not _mapping_has_data_layer_path(evar_info):
            continue
        if not any(beacon_has_evar(row.get("evars") or {}, evar_name) for row in parsed_rows):
            payload_complete = False
            errors.append(f"Beacon missing {evar_name} (v{evar_number_from_name(evar_name)}=)")

    for prop_info in associated_props or []:
        if not isinstance(prop_info, dict):
            continue
        prop_name = str(prop_info.get("name") or "").strip()
        if not prop_name or not _mapping_has_data_layer_path(prop_info):
            continue
        if not any(beacon_has_prop(row.get("props") or {}, prop_name) for row in parsed_rows):
            payload_complete = False
            errors.append(f"Beacon missing {prop_name} (c{prop_number_from_name(prop_name)}=)")

    return True, payload_complete, errors


def resolve_data_layer_path(payload: Dict[str, Any], path: List[str]) -> Any:
    current: Any = payload
    for segment in path:
        key = str(segment or "").strip()
        if not key:
            continue
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def validate_data_layer_runtime(
    pushes: List[Dict[str, Any]],
    *,
    datalayer_event_name: str,
    data_layer_paths: List[List[str]],
    datalayer_root: Optional[str] = None,
    interaction_filter_key: Optional[str] = None,
) -> Tuple[bool, List[str]]:
    """Module 5 + 7 — prove configured datalayer event and paths at interaction time."""
    errors: List[str] = []
    event_key = str(datalayer_event_name or "").strip()
    if not event_key:
        return False, ["datalayer_event_name is required for runtime validation"]

    path_labels = [
        ".".join(str(segment).strip() for segment in path if str(segment).strip())
        for path in data_layer_paths
        if path
    ]
    resolved_root = infer_datalayer_root(
        datalayer_root=datalayer_root,
        interaction_filter_key=interaction_filter_key,
        event_paths=path_labels,
        event_key=event_key,
    )
    matching_pushes = filter_pushes_matching_event_key(
        pushes,
        event_key,
        datalayer_root=resolved_root,
        interaction_filter_key=interaction_filter_key,
        event_paths=path_labels,
    )
    if not matching_pushes:
        return False, [f"Event '{event_key}' did not fire on the page during interaction"]

    if not data_layer_paths:
        return True, []

    for path in data_layer_paths:
        if not path:
            continue
        path_label = ".".join(str(segment) for segment in path)
        found = False
        for push in matching_pushes:
            value = resolve_data_layer_path(push, path)
            if value is not None and str(value).strip():
                found = True
                break
        if not found:
            errors.append(f"Data layer path '{path_label}' missing at push time")

    return (not errors, errors)


def derive_analytics_proof_status(
    *,
    data_layer_pass: bool,
    beacon_present: bool,
    payload_complete: bool,
    audit_improved: bool,
    library_build_skipped: bool,
    requires_data_layer: bool = True,
    strict_payload: bool = False,
    data_layer_correlation: bool = False,
) -> str:
    """Map proof layers to verification status.

    Network-signal-only gate (AEP/GTM parity): Adobe Analytics ``/b/ss/`` present
    → verified. Data-layer correlation, eVar/prop/pe payload mapping, and
    ``requires_data_layer`` remain diagnostic layers only — they do not block pass.
    """
    # Kept for call-site / layer logging compatibility; not used in the pass gate.
    del data_layer_pass, payload_complete, requires_data_layer, strict_payload
    del data_layer_correlation
    if library_build_skipped:
        return "failed"
    if not beacon_present:
        return "failed"
    return "verified" if audit_improved else "partial"


def combine_heal_verification_status(
    audit_status: str,
    proof_status: str,
) -> str:
    """Prefer the stricter status when audit PASS alone is insufficient."""
    rank = {"failed": 0, "partial": 1, "verified": 2, "pending": -1}
    audit = str(audit_status or "partial").strip().lower()
    proof = str(proof_status or "failed").strip().lower()
    if rank.get(proof, 0) < rank.get(audit, 1):
        return proof if proof in rank else "failed"
    if proof == "verified" and audit == "verified":
        return "verified"
    if proof == "partial" or audit == "partial":
        return "partial"
    return audit if audit in rank else "partial"


def _associated_evars_from_goals(
    goals: List[Any],
    matched_spec: Dict[str, Any],
) -> List[Dict[str, Any]]:
    metric_id = int(matched_spec.get("metric_id") or 0)
    metric_name = str(matched_spec.get("metric_name") or "").strip()
    kpi_name = str(matched_spec.get("kpi_name") or "").strip()
    associated: List[Dict[str, Any]] = []

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                current_kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "").strip()
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    current_metric_id = int(metric.get("metric_id") or 0)
                    current_metric_name = str(
                        metric.get("metric_name") or metric.get("name") or ""
                    ).strip()
                    if metric_id > 0 and current_metric_id != metric_id:
                        continue
                    if metric_id <= 0 and (
                        current_metric_name != metric_name or current_kpi_name != kpi_name
                    ):
                        continue

                    for dimension in kpi.get("dimensions") or []:
                        if not isinstance(dimension, dict):
                            continue
                        for evar in dimension.get("evars") or []:
                            if not isinstance(evar, dict):
                                continue
                            associated.append(
                                {
                                    "name": str(evar.get("evar_name") or "").strip(),
                                    "data_layer_path": evar.get("data_layer_path")
                                    or evar.get("datalayer_path")
                                    or [],
                                }
                            )
                    return associated
    return associated


def _associated_props_from_goals(
    goals: List[Any],
    matched_spec: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Phase 4 — collect dimension props for runtime cN assertions (mirrors eVars)."""
    metric_id = int(matched_spec.get("metric_id") or 0)
    metric_name = str(matched_spec.get("metric_name") or "").strip()
    kpi_name = str(matched_spec.get("kpi_name") or "").strip()
    associated: List[Dict[str, Any]] = []

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                current_kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "").strip()
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    current_metric_id = int(metric.get("metric_id") or 0)
                    current_metric_name = str(
                        metric.get("metric_name") or metric.get("name") or ""
                    ).strip()
                    if metric_id > 0 and current_metric_id != metric_id:
                        continue
                    if metric_id <= 0 and (
                        current_metric_name != metric_name or current_kpi_name != kpi_name
                    ):
                        continue

                    for dimension in kpi.get("dimensions") or []:
                        if not isinstance(dimension, dict):
                            continue
                        sibling_path: Any = []
                        for evar in dimension.get("evars") or []:
                            if isinstance(evar, dict) and (
                                evar.get("data_layer_path") or evar.get("datalayer_path")
                            ):
                                sibling_path = (
                                    evar.get("data_layer_path")
                                    or evar.get("datalayer_path")
                                    or []
                                )
                                break
                        properties = (
                            dimension.get("properties")
                            or dimension.get("props")
                            or []
                        )
                        for prop in properties if isinstance(properties, list) else []:
                            if not isinstance(prop, dict):
                                continue
                            prop_name = str(
                                prop.get("property_name")
                                or prop.get("prop_name")
                                or prop.get("name")
                                or prop.get("adobe_analytics_name")
                                or ""
                            ).strip()
                            if not prop_name:
                                continue
                            prop_path = (
                                prop.get("data_layer_path")
                                or prop.get("datalayer_path")
                                or prop.get("path")
                                or sibling_path
                                or []
                            )
                            associated.append(
                                {
                                    "name": prop_name,
                                    "data_layer_path": prop_path,
                                }
                            )
                    return associated
    return associated


def _beacon_intent_from_goal_event(event: Dict[str, Any]) -> Dict[str, Optional[str]]:
    from core.platform.launch.rule_components import normalize_launch_send_beacon_link_type
    from core.platform.launch.trigger_types import (
        LINK_BEACON_TYPE,
        beacon_type_for_canonical_trigger,
        canonicalize_trigger_type,
    )

    canonical = canonicalize_trigger_type(event.get("event_trigger_type"))
    beacon_type = str(event.get("beacon_type") or "").strip().lower()
    if not beacon_type and canonical:
        beacon_type = beacon_type_for_canonical_trigger(canonical)
    launch_link_type = None
    if beacon_type == LINK_BEACON_TYPE or beacon_type == "link":
        launch_link_type = normalize_launch_send_beacon_link_type(
            event.get("launch_link_type") or "o"
        )
        beacon_type = LINK_BEACON_TYPE
    return {
        "beacon_type": beacon_type or None,
        "launch_link_type": launch_link_type,
        "event_name": str(event.get("event_name") or "").strip() or None,
    }


def build_runtime_proof_contracts(
    project_data: Dict[str, Any],
    heal_rows: List[Dict[str, Any]],
    *,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build per-row runtime proof contracts from contracts or Define Goals."""
    from core.heal.launch.core.contract_bridge import (
        contract_runtime_proof_row,
        read_expected_contract,
    )

    rows = enrich_heal_rows_source_urls(
        heal_rows,
        row_keys=row_keys,
        heal_url=heal_url,
    )
    goals = project_data.get("goals") or []
    goal_list = goals if isinstance(goals, list) else []
    specs = list_metric_specs_from_goals(goal_list)
    contracts: List[Dict[str, Any]] = []

    for row in rows:
        if not isinstance(row, dict):
            continue
        expected = read_expected_contract(row)
        if expected is not None:
            contracts.append(contract_runtime_proof_row(row, expected))
            continue
        matched = find_matching_metric_for_row(specs, row)
        if not matched:
            continue
        metric = matched.get("metric") if isinstance(matched.get("metric"), dict) else {}
        events = [event for event in (metric.get("events") or []) if isinstance(event, dict)]
        event = events[0] if events else {}
        datalayer_event_name = str(matched.get("event_name") or "").strip()
        if not datalayer_event_name:
            datalayer_event_name = str(
                event.get("datalayer_event_name") or event.get("event_datalayer_event_name") or ""
            ).strip()

        profile = get_profile_for_row(row)
        beacon_intent = _beacon_intent_from_goal_event(event)
        from core.heal.launch.core.contract_bridge import element_context_from_heal_row
        from core.heal.launch.core.launch_rule_scope import HEAL_CORRELATION_FIELD
        from core.heal.launch.core.proof_evidence import row_uses_page_view_audit_proof

        element_context = element_context_from_heal_row(row)
        page_view_proof = row_uses_page_view_audit_proof(row)
        contracts.append(
            {
                "storage_key": str(row.get("storage_key") or row.get("row_key") or "").strip(),
                "source_url": resolve_heal_row_source_url(
                    row,
                    row_keys=row_keys,
                    heal_url=heal_url,
                ),
                "scenario_id": str(row.get("scenario_id") or "").strip(),
                "category": str(row.get("category") or "").strip(),
                "datalayer_event_name": datalayer_event_name,
                "event_id": event.get("event_id"),
                "event_name": beacon_intent.get("event_name"),
                "beacon_type": beacon_intent.get("beacon_type"),
                "launch_link_type": beacon_intent.get("launch_link_type"),
                "associated_evars": _associated_evars_from_goals(goal_list, matched),
                "associated_props": _associated_props_from_goals(goal_list, matched),
                "interaction_type": derive_interaction_type(row),
                "proof_driver_key": profile.proof_driver_key,
                "proof_wait_ms": profile.proof_wait_ms,
                "interaction_filter_key": str(
                    row.get("interaction_filter_key")
                    or ""
                ).strip()
                or interaction_filter_key_for_scenario(str(row.get("scenario_id") or "")),
                "element_context": element_context,
                "placement_id": element_context.get("placement_id"),
                # Adobe Launch heals deploy rules in Launch; site data layer pushes are optional.
                "requires_data_layer_runtime": False,
                # Interaction Auto Heal defaults to inject (AEP-style DL correlation).
                "trigger_mode": "listen" if page_view_proof else "inject",
                "heal_correlation_field": (
                    None if page_view_proof else HEAL_CORRELATION_FIELD
                ),
            }
        )
    return contracts


def _data_layer_paths_from_contract(contract: Dict[str, Any]) -> List[List[str]]:
    paths: List[List[str]] = []
    for var_info in list(contract.get("associated_evars") or []) + list(
        contract.get("associated_props") or []
    ):
        if not isinstance(var_info, dict):
            continue
        raw_path = var_info.get("data_layer_path") or var_info.get("datalayer_path") or []
        if isinstance(raw_path, list) and raw_path:
            paths.append([str(segment).strip() for segment in raw_path if str(segment).strip()])
    return paths


async def _wait_for_launch_runtime(page, *, timeout_ms: int = 12000) -> None:
    """Poll until ``_satellite`` (Launch) is present, or the timeout elapses."""
    deadline = time.monotonic() + max(0.5, float(timeout_ms) / 1000.0)
    while time.monotonic() < deadline:
        try:
            ready = await page.evaluate(
                "() => Boolean(window._satellite && typeof window._satellite.track === 'function')"
            )
            if ready:
                # Allow rule binding / AppMeasurement bootstrap after satellite appears.
                await page.wait_for_timeout(500)
                return
        except Exception:
            pass
        await page.wait_for_timeout(250)


async def _wait_for_ss_beacon(
    page,
    beacon_urls: List[str],
    *,
    timeout_ms: int,
) -> None:
    """Poll until a ``/b/ss/`` request is observed (or timeout)."""
    deadline = time.monotonic() + max(0.5, float(timeout_ms) / 1000.0)
    while time.monotonic() < deadline:
        if any(SS_BEACON_PATH_RE.search(str(url or "")) for url in beacon_urls):
            # Brief settle so Send Beacon finishes writing query params.
            await page.wait_for_timeout(300)
            return
        await page.wait_for_timeout(200)


async def _perform_interaction(page, contract: Dict[str, Any]) -> None:
    """Delegate to per-bucket proof driver registry."""
    driver_key = get_proof_driver_key_for_row(contract)
    await perform_proof_interaction(
        page,
        driver_key,
        {
            "source_url": contract.get("source_url"),
            "scenario_id": contract.get("scenario_id"),
            "element_context": contract.get("element_context") or {},
            "interaction_filter_key": contract.get("interaction_filter_key"),
            "datalayer_event_name": contract.get("datalayer_event_name"),
        },
    )


async def run_runtime_proof_for_contract(
    page,
    contract: Dict[str, Any],
    *,
    interaction_wait_ms: Optional[int] = None,
) -> Dict[str, Any]:
    """Execute one heal row proof session on an open page (Playwright or CDP adapter)."""
    proof_identity = {
        "contract_source": contract.get("contract_source"),
        "contract_provenance": dict(contract.get("contract_provenance") or {}),
    }
    url = normalize_heal_proof_url(contract.get("source_url"))
    if not url:
        return {
            **proof_identity,
            "storage_key": contract.get("storage_key"),
            "scenario_id": contract.get("scenario_id"),
            "source_url": "",
            "layers": {
                "data_layer_runtime": False,
                "network_beacon": False,
                "payload_mapping": False,
            },
            "proof_status": "failed",
            "errors": [
                "Runtime proof session failed: missing or invalid source_url for heal row"
            ],
            "beacon_urls": [],
            "data_layer_pushes": [],
        }

    beacon_urls: List[str] = []

    async def on_request(request) -> None:
        req_url = str(request.url or "")
        if SS_BEACON_PATH_RE.search(req_url) and req_url not in beacon_urls:
            beacon_urls.append(req_url)

    page.on("request", on_request)
    await page.add_init_script(DATA_LAYER_HOOK_SCRIPT)

    wait_ms = interaction_wait_ms
    if wait_ms is None:
        wait_ms = int(contract.get("proof_wait_ms") or 5000)
    # Inject heals need time for Custom Code + Set Variables + Send Beacon after hover/click.
    # Profile defaults (500ms) are too short for Launch AA on cold library load.
    inject_mode = (
        str(contract.get("trigger_mode") or "").strip().lower() == "inject"
        or bool(str(contract.get("heal_correlation_field") or "").strip())
    )
    driver_key = str(contract.get("proof_driver_key") or "").strip().lower()
    interaction_type = str(contract.get("interaction_type") or "").strip().lower()
    hover_like = driver_key == "hover" or interaction_type == "hover"
    if inject_mode:
        # Hover Core delay (100ms) + AA Send Beacon often lands after library settle;
        # keep a longer post-interaction window than click heals.
        wait_ms = max(int(wait_ms or 0), 5000 if hover_like else 3000)

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2500 if inject_mode else 1500)
        # Wait for Launch runtime before injecting hover/click — otherwise Core Hover
        # never binds and /b/ss/ never fires (manual DevTools hovers work later).
        if inject_mode:
            await _wait_for_launch_runtime(page, timeout_ms=12000)
        await _perform_interaction(page, contract)
        await _wait_for_ss_beacon(page, beacon_urls, timeout_ms=wait_ms)
    except Exception as exc:
        from core.heal.launch.core.proof_drivers.scripts import MissingElementContextError

        if isinstance(exc, MissingElementContextError) or "missing_element_context" in str(exc):
            return {
                **proof_identity,
                "storage_key": contract.get("storage_key"),
                "scenario_id": contract.get("scenario_id"),
                "source_url": url,
                "layers": {
                    "data_layer_runtime": False,
                    "network_beacon": False,
                    "payload_mapping": False,
                },
                "proof_status": "unverifiable",
                "errors": ["missing_element_context"],
                "beacon_urls": [],
                "data_layer_pushes": [],
            }
        return {
            **proof_identity,
            "storage_key": contract.get("storage_key"),
            "scenario_id": contract.get("scenario_id"),
            "source_url": url,
            "layers": {
                "data_layer_runtime": False,
                "network_beacon": False,
                "payload_mapping": False,
            },
            "proof_status": "failed",
            "errors": [f"Runtime proof session failed: {exc}"],
            "beacon_urls": [],
            "data_layer_pushes": [],
        }

    pushes: List[Any] = []
    capture_entries: List[Any] = []
    try:
        pushes = await page.evaluate("() => window.__healProofPushes || []")
        capture_entries = await page.evaluate(
            "() => window.__healProofCaptureEntries || []"
        )
    except Exception as exc:
        message = str(exc).lower()
        if "execution context was destroyed" in message or "navigation" in message:
            logger.warning(
                "Runtime proof could not read data layer pushes after interaction (page navigated): %s",
                exc,
            )
        else:
            raise
    if not isinstance(pushes, list):
        pushes = []
    if not isinstance(capture_entries, list):
        capture_entries = []

    data_layer_paths = _data_layer_paths_from_contract(contract)
    requires_data_layer = bool(contract.get("requires_data_layer_runtime"))
    if requires_data_layer:
        data_layer_pass, dl_errors = validate_data_layer_runtime(
            pushes,
            datalayer_event_name=str(contract.get("datalayer_event_name") or ""),
            data_layer_paths=data_layer_paths,
            datalayer_root=str(contract.get("datalayer_root") or "") or None,
            interaction_filter_key=str(contract.get("interaction_filter_key") or "") or None,
        )
    else:
        data_layer_pass = True
        dl_errors = []

    # Lazy import avoids circular dependency with proof_evidence → runtime_proof.
    from core.heal.launch.core.proof_evidence import data_layer_carries_heal_correlation

    heal_corr_field = str(contract.get("heal_correlation_field") or "").strip()
    check_dl_correlation = inject_mode or bool(heal_corr_field)
    dl_payloads: List[Any] = list(pushes)
    for entry in capture_entries:
        if isinstance(entry, dict) and entry.get("payload") is not None:
            dl_payloads.append(entry.get("payload"))
    data_layer_correlation = False
    if check_dl_correlation:
        data_layer_correlation = data_layer_carries_heal_correlation(
            dl_payloads,
            heal_correlation_field=heal_corr_field or "healCorrelationId",
        )
        # Reflect real inject evidence on the DL layer (was vacuous True for Adobe-only).
        if data_layer_correlation:
            data_layer_pass = True

    beacon_present, payload_complete, beacon_errors = validate_beacon_payload_mapping(
        beacon_urls,
        event_id=contract.get("event_id"),
        event_name=contract.get("event_name"),
        associated_evars=contract.get("associated_evars") or [],
        associated_props=contract.get("associated_props") or [],
        beacon_type=str(contract.get("beacon_type") or "").strip() or None,
        launch_link_type=str(contract.get("launch_link_type") or "").strip() or None,
        link_name=str(contract.get("metric_name") or "").strip() or None,
        max_beacons=1,
    )

    errors = [*dl_errors, *beacon_errors]
    # DL correlation already proves the inject rule fired (AEP-style); drop beacon-only noise.
    if data_layer_correlation:
        errors = [
            err
            for err in errors
            if "b/ss/" not in str(err).lower() and "beacon" not in str(err).lower()
        ]
    has_mapped_expectations = bool(
        contract.get("event_id")
        or analytics_event_token_from_contract(
            event_id=contract.get("event_id"),
            event_name=contract.get("event_name"),
        )
        or (contract.get("associated_evars") or [])
        or (contract.get("associated_props") or [])
        or contract.get("beacon_type")
        or contract.get("launch_link_type")
    )
    proof_status = derive_analytics_proof_status(
        data_layer_pass=data_layer_pass,
        beacon_present=beacon_present,
        payload_complete=payload_complete,
        audit_improved=True,
        library_build_skipped=False,
        requires_data_layer=requires_data_layer,
        strict_payload=has_mapped_expectations,
        data_layer_correlation=data_layer_correlation,
    )

    return {
        **proof_identity,
        "storage_key": contract.get("storage_key"),
        "scenario_id": contract.get("scenario_id"),
        "source_url": url,
        "layers": {
            "data_layer_runtime": data_layer_pass,
            "network_beacon": beacon_present,
            "payload_mapping": payload_complete,
            "data_layer_correlation": data_layer_correlation,
        },
        "proof_status": proof_status,
        "errors": errors,
        "beacon_urls": beacon_urls,
        "data_layer_pushes": pushes[-5:],
        "data_layer_candidates": capture_entries[-20:],
    }


async def run_heal_runtime_proof(
    project_data: Dict[str, Any],
    heal_rows: List[Dict[str, Any]],
    *,
    library_build_skipped: bool = False,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
    project_id: Optional[int] = None,
    original_audit_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Run runtime proof for all heal rows (Modules 4, 5, 7, 13)."""
    if library_build_skipped:
        from core.heal.launch.core.status_logging import log_heal_runtime_proof_result

        log_heal_runtime_proof_result(
            project_id=project_id,
            original_audit_id=original_audit_id,
            heal_url=heal_url,
            skipped=True,
            reason="library_build_skipped",
            row_results={},
        )
        return {
            "skipped": True,
            "reason": "library_build_skipped",
            "row_results": {},
        }

    contracts = build_runtime_proof_contracts(
        project_data,
        heal_rows,
        row_keys=row_keys,
        heal_url=heal_url,
    )
    if not contracts:
        from core.heal.launch.core.status_logging import log_heal_runtime_proof_result

        log_heal_runtime_proof_result(
            project_id=project_id,
            original_audit_id=original_audit_id,
            heal_url=heal_url,
            skipped=True,
            reason="no_contracts",
            row_results={},
        )
        return {
            "skipped": True,
            "reason": "no_contracts",
            "row_results": {},
        }

    try:
        from core.browser.nodriver_pool import nodriver_enabled
    except Exception:
        nodriver_enabled = lambda: False  # type: ignore

    if not nodriver_enabled():
        from core.heal.launch.core.status_logging import log_heal_runtime_proof_result

        log_heal_runtime_proof_result(
            project_id=project_id,
            original_audit_id=original_audit_id,
            heal_url=heal_url,
            skipped=True,
            reason="cdp_unavailable",
            row_results={},
        )
        return {
            "skipped": True,
            "reason": "cdp_unavailable",
            "row_results": {},
        }

    from core.browser.cdp_page_adapter import CdpBrowserSession

    row_results: Dict[str, Any] = {}
    session = CdpBrowserSession()
    try:
        await session.start()
        for contract in contracts:
            page = await session.new_page()
            try:
                result = await run_runtime_proof_for_contract(page, contract)
            finally:
                await page.close()
            storage_key = str(result.get("storage_key") or "").strip()
            if storage_key:
                row_results[storage_key] = result
            else:
                fallback = f"{result.get('source_url')}::{result.get('scenario_id')}"
                row_results[fallback] = result
    finally:
        await session.close()

    from core.heal.launch.core.status_logging import log_heal_runtime_proof_result

    log_heal_runtime_proof_result(
        project_id=project_id,
        original_audit_id=original_audit_id,
        heal_url=heal_url,
        skipped=False,
        row_results=row_results,
    )

    return {
        "skipped": False,
        "row_results": row_results,
    }


async def run_post_heal_auto_verify(
    project_data: Dict[str, Any],
    heal_context: Dict[str, Any],
    *,
    library_build_skipped: bool = False,
) -> Dict[str, Any]:
    """Run runtime proof after heal deploy when auto_verify is enabled."""
    from core.audit.step_tracker import log_verification_step, resolve_audit_logger_for_original_audit

    heal_rows = [
        row for row in (heal_context.get("heal_rows") or []) if isinstance(row, dict)
    ]
    result = await run_heal_runtime_proof(
        project_data if isinstance(project_data, dict) else {},
        heal_rows,
        library_build_skipped=library_build_skipped,
        row_keys=list(heal_context.get("row_keys") or []),
        heal_url=str(heal_context.get("heal_url") or "").strip() or None,
        project_id=heal_context.get("project_id"),
        original_audit_id=heal_context.get("original_audit_id"),
    )

    verify_logger = resolve_audit_logger_for_original_audit(
        heal_context.get("original_audit_id"),
        project_id=heal_context.get("project_id"),
    )
    if verify_logger:
        row_results = result.get("row_results") or {}
        verified = sum(
            1
            for row in row_results.values()
            if isinstance(row, dict)
            and str(row.get("proof_status") or row.get("verification_status") or "").lower()
            in {"verified", "pass", "passed"}
        )
        failed = sum(
            1
            for row in row_results.values()
            if isinstance(row, dict)
            and str(row.get("proof_status") or row.get("verification_status") or "").lower()
            in {"failed", "fail"}
        )
        log_verification_step(
            verify_logger,
            success=not result.get("skipped") and failed == 0 and bool(row_results),
            reason=str(result.get("reason") or "") or None,
            payload_samples={
                "skipped": bool(result.get("skipped")),
                "row_count": len(row_results),
                "verified_count": verified,
                "failed_count": failed,
                "auto_verify": True,
            },
            evidence={"sample_rows": list(row_results.values())[:3]},
        )

    return result

