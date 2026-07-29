"""Structured audit scenario metadata for Adobe Auto Heal (DB-backed interaction mappings)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from core.heal.interaction_config import get_heal_interaction_mappings
from core.heal.mappings import HealInteractionMappings


def _mappings() -> HealInteractionMappings:
    return get_heal_interaction_mappings()


def scenario_issue_types_map() -> Dict[str, List[str]]:
    return _mappings().scenario_issue_types


def launch_infrastructure_scenario_ids() -> Set[str]:
    """Infrastructure / page-load scenario ids from heal mappings + static audit list."""
    from core.audit.infrastructure_scenarios import INFRASTRUCTURE_SCENARIO_IDS

    return set(_mappings().launch_infrastructure_scenario_ids) | {
        str(sid).strip().lower() for sid in INFRASTRUCTURE_SCENARIO_IDS if str(sid).strip()
    }


def interaction_types_requiring_rules() -> Set[str]:
    return _mappings().interaction_types_requiring_rules


def issue_type_to_interaction_map() -> Dict[str, str]:
    return _mappings().issue_type_to_interaction


def form_phase_trigger_types_map() -> Dict[str, Set[str]]:
    return _mappings().form_phase_trigger_types


def interaction_trigger_types_map() -> Dict[str, Set[str]]:
    return _mappings().interaction_trigger_types


def path_roots_by_interaction_map() -> Dict[str, Set[str]]:
    return _mappings().path_roots_by_interaction


def is_form_tracking_scenario_id(scenario_id: str) -> bool:
    return str(scenario_id or "").strip().lower().startswith("form_tracking_")


CLICK_PROBE_SCENARIO_IDS = frozenset(
    {
        "click_to_phone_tracking",
        "click_to_whatsapp_tracking",
        "dropdown_menu_tracking",
        "location_interaction_tracking",
        "click_to_top_tracking",
    }
)

# Prescriptive probe scenarios → blueprint interaction_filter_key (config-driven matching).
SCENARIO_INTERACTION_FILTER_KEYS: Dict[str, str] = {
    "adobe_page_view": "page_load",
    "aep_page_view": "page_load",
    "ga4_page_view_coverage": "page_load",
    "cdp_launch_page_load": "page_load",
    "cdp_aep_websdk_page_load": "page_load",
    "cdp_gtm_page_load": "page_load",
    "click_to_phone_tracking": "click_phone",
    "click_to_whatsapp_tracking": "click_whatsapp",
    "click_to_top_tracking": "click_to_top",
    "dropdown_menu_tracking": "dropdown",
    "location_interaction_tracking": "location",
}


def interaction_filter_key_for_scenario(scenario_id: str) -> str:
    """Resolve interaction_filter_key for a heal scenario when the row omits it."""
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return ""
    hardcoded = str(SCENARIO_INTERACTION_FILTER_KEYS.get(sid) or "").strip()
    if hardcoded:
        return hardcoded
    try:
        from core.audit.interaction_filter_service import get_audit_interaction_filters

        resolved = get_audit_interaction_filters().resolve_filter_key(sid, {})
        return str(resolved or "").strip()
    except Exception:
        return ""


def is_cta_interaction_scenario_id(scenario_id: str) -> bool:
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return False
    if sid in {
        "button_click_tracking",
        "button_tracking_summary",
        "aep_button_click_tracking",
        *CLICK_PROBE_SCENARIO_IDS,
    }:
        return True
    return sid.startswith("cta_interaction_")


def _collect_path_roots(spec: Dict[str, Any]) -> Set[str]:
    roots: Set[str] = set()
    for path in spec.get("event_paths") or []:
        root = str(path).split(".", 1)[0].strip().lower()
        if root:
            roots.add(root)
    return roots


def derive_metric_interaction_type(spec: Dict[str, Any]) -> str:
    roots = _collect_path_roots(spec)
    path_roots = path_roots_by_interaction_map()
    for interaction, allowed_roots in path_roots.items():
        if roots.intersection(allowed_roots):
            return interaction

    trigger_types = spec.get("trigger_types") or set()
    if "scroll" in trigger_types:
        return "Scroll"
    if "focus" in trigger_types or "submit" in trigger_types:
        return "Form"
    if "mouseover" in trigger_types or "mouseenter" in trigger_types:
        return "Hover"
    if "click" in trigger_types and "pageload" not in trigger_types:
        return "Click"
    if "pageload" in trigger_types or spec.get("has_pageload_trigger"):
        return "Page Load"
    return "Page Load"


def _path_roots_match_interaction(roots: Set[str], interaction: str) -> bool:
    allowed = path_roots_by_interaction_map().get(interaction, set())
    return bool(roots.intersection(allowed))


def parse_form_tracking_scenario(scenario_id: str) -> Optional[Dict[str, Any]]:
    """Parse form_tracking_{index}_{phase} without regex."""
    sid = str(scenario_id or "").strip()
    prefix = "form_tracking_"
    if not sid.lower().startswith(prefix):
        return None
    remainder = sid[len(prefix) :]
    if "_" not in remainder:
        return None
    index_text, phase = remainder.split("_", 1)
    if not index_text.isdigit() or not phase:
        return None
    return {
        "form_index": int(index_text),
        "phase": phase,
        "phase_key": phase.lower().replace("_", ""),
    }


def scenario_to_issue_types(scenario_id: str) -> List[str]:
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return []
    mapped = scenario_issue_types_map().get(sid)
    if mapped:
        return list(mapped)
    if is_form_tracking_scenario_id(sid):
        return ["Form"]
    if is_cta_interaction_scenario_id(sid):
        return ["Button / CTA"]
    return []


def collect_heal_issue_types(heal_context: Dict[str, Any]) -> List[str]:
    explicit = [str(t).strip() for t in (heal_context.get("issue_types") or []) if str(t).strip()]
    derived: List[str] = []
    for scenario_id in heal_context.get("scenario_ids") or []:
        derived.extend(scenario_to_issue_types(str(scenario_id)))
    return list(dict.fromkeys(explicit + derived))


def derive_interaction_type(row: Dict[str, Any]) -> str:
    """Classify heal row interaction from scenario registry and category (no metric-name patterns)."""
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    category = str(row.get("category") or "").strip().lower()
    issue_map = issue_type_to_interaction_map()

    for issue_type in scenario_to_issue_types(scenario_id):
        interaction = issue_map.get(issue_type)
        if interaction:
            return interaction

    if is_form_tracking_scenario_id(scenario_id):
        return "Form"

    if "form" in category:
        return "Form"
    if "scroll" in category:
        return "Scroll"
    if "search" in category:
        return "Search"
    if "video" in category:
        return "Video"
    if "hover" in category:
        return "Hover"
    if "interaction" in category or "cta" in category or "button" in category:
        return "Click"

    if scenario_id in launch_infrastructure_scenario_ids():
        return "Page Load"

    return "Page Load"


def heal_rows_from_context(heal_context: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build heal row objects from explicit rows, row_keys, or scenario_ids.

    When scenario_ids / row_keys are present they are the authoritative selection.
    Explicit heal_rows may carry contracts/evidence for those rows, but must not
    broaden the heal beyond what the user selected (e.g. CTA/Hover rows must not
    leak into a page_load-only infrastructure heal).
    """
    from core.heal.launch.core.contract_bridge import normalize_heal_row

    explicit_rows = heal_context.get("heal_rows") or heal_context.get("rows") or []
    rows: List[Dict[str, Any]] = []
    for item in explicit_rows:
        if not isinstance(item, dict):
            continue
        normalized = normalize_heal_row(item)
        if normalized:
            # Preserve selection keys used to intersect with row_keys.
            for key in ("row_key", "storage_key", "interaction_filter_key", "category"):
                if key in item and key not in normalized and item.get(key) is not None:
                    normalized[key] = item.get(key)
            rows.append(normalized)
            continue
        scenario_id = str(item.get("scenario_id") or "").strip()
        if not scenario_id:
            continue
        rows.append(
            {
                "scenario_id": scenario_id,
                "category": str(item.get("category") or "").strip(),
                "scenario_title": str(item.get("scenario_title") or "").strip(),
                "row_key": str(item.get("row_key") or "").strip(),
                "storage_key": str(item.get("storage_key") or "").strip(),
                "interaction_filter_key": str(item.get("interaction_filter_key") or "").strip(),
            }
        )

    selected_scenarios = {
        str(s).strip().lower()
        for s in (heal_context.get("scenario_ids") or [])
        if str(s).strip()
    }
    selected_row_keys = {
        str(k).strip() for k in (heal_context.get("row_keys") or []) if str(k).strip()
    }
    for row_key in selected_row_keys:
        parsed = parse_heal_storage_key(row_key)
        sid = str(parsed.get("scenario_id") or "").strip().lower()
        if sid:
            selected_scenarios.add(sid)

    if rows and (selected_scenarios or selected_row_keys):
        filtered: List[Dict[str, Any]] = []
        for row in rows:
            sid = str(row.get("scenario_id") or "").strip().lower()
            row_key = str(row.get("row_key") or row.get("storage_key") or "").strip()
            if selected_row_keys and row_key and row_key in selected_row_keys:
                filtered.append(row)
            elif selected_scenarios and sid in selected_scenarios:
                filtered.append(row)
        if filtered:
            return filtered
        rows = []

    if rows:
        return rows

    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
    categories_by_scenario: Dict[str, str] = {}
    for row_key in heal_context.get("row_keys") or []:
        parsed = parse_heal_storage_key(str(row_key))
        if parsed.get("scenario_id"):
            categories_by_scenario[parsed["scenario_id"]] = parsed.get("category") or ""

    for scenario_id in scenario_ids:
        filter_key = interaction_filter_key_for_scenario(scenario_id)
        row: Dict[str, Any] = {
            "scenario_id": scenario_id,
            "category": categories_by_scenario.get(scenario_id, ""),
            "scenario_title": "",
        }
        if filter_key:
            row["interaction_filter_key"] = filter_key
        rows.append(row)

    return rows


def parse_heal_storage_key(storage_key: str) -> Dict[str, str]:
    """
    Parse heal storage keys:
    - url::category::scenario_id::url_index
    - category::scenario_id::url_index
    """
    text = str(storage_key or "").strip()
    if not text:
        return {}

    if "::" in text:
        parts = text.split("::")
        if len(parts) >= 4 and parts[0].startswith("http"):
            return {
                "url": parts[0],
                "category": parts[1],
                "scenario_id": parts[2],
                "url_index": parts[3],
            }
        if len(parts) >= 3:
            return {
                "category": parts[0],
                "scenario_id": parts[1],
                "url_index": parts[2],
            }

    return {"scenario_id": text}


def heal_selection_requires_tracking_rules(heal_context: Dict[str, Any]) -> bool:
    """True when the heal selection needs Launch rules from Define Goals metrics."""
    rows = heal_rows_from_context(heal_context)
    infrastructure = launch_infrastructure_scenario_ids()
    requires_rules = interaction_types_requiring_rules()

    if not rows:
        scenario_ids = [str(s).strip().lower() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
        if not scenario_ids:
            return True
        return not all(scenario_id in infrastructure for scenario_id in scenario_ids)

    for row in rows:
        interaction = derive_interaction_type(row)
        if interaction in requires_rules:
            return True
        if is_form_tracking_scenario_id(str(row.get("scenario_id") or "")):
            return True

    scenario_keys = [str(row.get("scenario_id") or "").strip().lower() for row in rows if row.get("scenario_id")]
    if not scenario_keys:
        return True
    return not all(scenario_id in infrastructure for scenario_id in scenario_keys)
