"""Structured audit scenario metadata for Adobe Auto Heal (mirrors frontend registry)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

SCENARIO_ISSUE_TYPES: Dict[str, List[str]] = {
    "adobe_launch": ["Tag presence"],
    "aep_alloy_launch": ["Tag presence"],
    "adobe_analytics_beacons": ["Tag presence"],
    "adobe_analytics_js": ["Library validation"],
    "rsid_detection": ["Library validation"],
    "pagename_detection": ["Library validation"],
    "multiple_report_suite": ["Tag firing behavior"],
    "multiple_server_calls": ["Tag firing behavior"],
    "button_click_tracking": ["Button / CTA"],
    "button_tracking_summary": ["Button / CTA"],
    "aep_button_click_tracking": ["Button / CTA"],
    "scroll_depth_tracking": ["Scroll depth"],
    "page404_error_tagging": ["Error page"],
    "gtm_tag_presence": ["Tag presence"],
    "gtm_library_validation": ["Library validation"],
    "gtm_error_detection": ["Error page"],
}

LAUNCH_INFRASTRUCTURE_SCENARIO_IDS: Set[str] = {
    "adobe_launch",
    "aep_alloy_launch",
    "adobe_analytics_beacons",
    "adobe_analytics_js",
    "rsid_detection",
    "pagename_detection",
    "multiple_report_suite",
    "multiple_server_calls",
    "aep_config_id",
    "aep_interact_ee",
    "aep_page_view",
    "gtm_tag_presence",
    "gtm_library_validation",
    "gtm_error_detection",
}

INTERACTION_TYPES_REQUIRING_RULES: Set[str] = {
    "Form",
    "Click",
    "Scroll",
    "Search",
    "Video",
    "Hover",
}

ISSUE_TYPE_TO_INTERACTION: Dict[str, str] = {
    "Form": "Form",
    "Button / CTA": "Click",
    "Scroll depth": "Scroll",
    "Internal search": "Search",
    "Error page": "Page Load",
    "Tag presence": "Page Load",
    "Library validation": "Page Load",
    "Tracking stability": "Page Load",
    "Tag firing behavior": "Page Load",
}

FORM_PHASE_TRIGGER_TYPES: Dict[str, Set[str]] = {
    "formstart": {"focus"},
    "formsubmit": {"submit"},
    "fielderror": {"click", "change"},
    "formload": {"pageload", "click"},
    "formabandon": {"click", "blur"},
}

INTERACTION_TRIGGER_TYPES: Dict[str, Set[str]] = {
    "Form": {"focus", "submit", "click", "blur", "change"},
    "Click": {"click"},
    "Scroll": {"scroll", "pageload"},
    "Search": {"click", "submit", "pageload"},
    "Video": {"click", "pageload"},
    "Hover": {"click", "mouseover"},
    "Page Load": {"pageload"},
}


def is_form_tracking_scenario_id(scenario_id: str) -> bool:
    return str(scenario_id or "").strip().lower().startswith("form_tracking_")


def is_cta_interaction_scenario_id(scenario_id: str) -> bool:
    sid = str(scenario_id or "").strip().lower()
    if not sid:
        return False
    if sid in {
        "button_click_tracking",
        "button_tracking_summary",
        "aep_button_click_tracking",
    }:
        return True
    return sid.startswith("cta_interaction_")


PATH_ROOTS_BY_INTERACTION: Dict[str, Set[str]] = {
    "Click": {"internalcampaign"},
    "Form": {"form"},
    "Search": {"searches", "search"},
    "Scroll": {"scroll"},
    "Video": {"video"},
    "Page Load": {"page"},
}


def _collect_path_roots(spec: Dict[str, Any]) -> Set[str]:
    roots: Set[str] = set()
    for path in spec.get("event_paths") or []:
        root = str(path).split(".", 1)[0].strip().lower()
        if root:
            roots.add(root)
    return roots


def derive_metric_interaction_type(spec: Dict[str, Any]) -> str:
    roots = _collect_path_roots(spec)
    if "internalcampaign" in roots:
        return "Click"
    if "form" in roots:
        return "Form"
    if "searches" in roots or "search" in roots:
        return "Search"
    if "scroll" in roots:
        return "Scroll"
    if "video" in roots:
        return "Video"

    trigger_types = spec.get("trigger_types") or set()
    if "scroll" in trigger_types:
        return "Scroll"
    if "focus" in trigger_types or "submit" in trigger_types:
        return "Form"
    if "click" in trigger_types and "pageload" not in trigger_types:
        return "Click"
    if "pageload" in trigger_types or spec.get("has_pageload_trigger"):
        return "Page Load"
    return "Page Load"


def _path_roots_match_interaction(roots: Set[str], interaction: str) -> bool:
    allowed = PATH_ROOTS_BY_INTERACTION.get(interaction, set())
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
    mapped = SCENARIO_ISSUE_TYPES.get(sid)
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

    for issue_type in scenario_to_issue_types(scenario_id):
        interaction = ISSUE_TYPE_TO_INTERACTION.get(issue_type)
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
    if "interaction" in category or "cta" in category or "button" in category:
        return "Click"

    if scenario_id in LAUNCH_INFRASTRUCTURE_SCENARIO_IDS:
        return "Page Load"

    return "Page Load"


def heal_rows_from_context(heal_context: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build heal row objects from explicit rows, row_keys, or scenario_ids."""
    explicit_rows = heal_context.get("heal_rows") or heal_context.get("rows") or []
    rows: List[Dict[str, Any]] = []
    for item in explicit_rows:
        if not isinstance(item, dict):
            continue
        scenario_id = str(item.get("scenario_id") or "").strip()
        if not scenario_id:
            continue
        rows.append(
            {
                "scenario_id": scenario_id,
                "category": str(item.get("category") or "").strip(),
                "scenario_title": str(item.get("scenario_title") or "").strip(),
            }
        )

    if rows:
        return rows

    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
    categories_by_scenario: Dict[str, str] = {}
    for row_key in heal_context.get("row_keys") or []:
        parsed = parse_heal_storage_key(str(row_key))
        if parsed.get("scenario_id"):
            categories_by_scenario[parsed["scenario_id"]] = parsed.get("category") or ""

    for scenario_id in scenario_ids:
        rows.append(
            {
                "scenario_id": scenario_id,
                "category": categories_by_scenario.get(scenario_id, ""),
                "scenario_title": "",
            }
        )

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
    if not rows:
        scenario_ids = [str(s).strip().lower() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
        if not scenario_ids:
            return True
        return not all(scenario_id in LAUNCH_INFRASTRUCTURE_SCENARIO_IDS for scenario_id in scenario_ids)

    for row in rows:
        interaction = derive_interaction_type(row)
        if interaction in INTERACTION_TYPES_REQUIRING_RULES:
            return True
        if is_form_tracking_scenario_id(str(row.get("scenario_id") or "")):
            return True

    scenario_keys = [str(row.get("scenario_id") or "").strip().lower() for row in rows if row.get("scenario_id")]
    if not scenario_keys:
        return True
    return not all(scenario_id in LAUNCH_INFRASTRUCTURE_SCENARIO_IDS for scenario_id in scenario_keys)
