from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from core.platform.gtm.ga4_collect_utils import (
    GTM_AUTH_INTERACTION_FILTER_KEYS,
    GTM_FEEDBACK_INTERACTION_FILTER_KEYS,
    GTM_FORM_START_INTERACTION_FILTER_KEYS,
    GTM_GESTURE_INTERACTION_FILTER_KEYS,
    GTM_HOVER_INTERACTION_FILTER_KEYS,
    GTM_INPUT_INTERACTION_FILTER_KEYS,
    GTM_MEDIA_INTERACTION_FILTER_KEYS,
    GTM_NAVIGATION_INTERACTION_FILTER_KEYS,
    GTM_POPUP_INTERACTION_FILTER_KEYS,
    GTM_SEARCH_INTERACTION_FILTER_KEYS,
    GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS,
    GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS,
)



SEARCH_KEYWORD = "search.keyword"

def to_ga4_param_name(value: str) -> str:
    """
    Convert a label into a GA4-ish param key (camelCase).
    Examples: "Form Name" -> "formName", "Application Status" -> "applicationStatus".
    """
    raw = str(value or "").strip()
    if not raw:
        return ""
    parts = re.split(r"[^A-Za-z0-9]+", raw)
    parts = [p for p in parts if p]
    if not parts:
        return ""
    first = parts[0][0:1].lower() + parts[0][1:]
    rest = [(p[0:1].upper() + p[1:]) for p in parts[1:]]
    return "".join([first] + rest)


def coerce_first_path(value: Any) -> Optional[str]:
    """Accept data_layer_path shapes from UI/DB and return a single dot-path string."""
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        return s or None
    if isinstance(value, list) and value:
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
    return None


def _normalize_datalayer_path(raw_path: Optional[str], *, dimension_name: str = "") -> Optional[str]:
    """
    Normalize legacy/misaligned paths to the canonical data layer document paths.

    Examples:
    - searches.withResult / searches.withoutResult / searches.resultClick -> search.keyword
    - Empty path for common dimensions -> inject canonical default
    """
    dim_lower = (dimension_name or "").strip().lower()
    p = (raw_path or "").strip()

    # Default paths when UI stored none (common in some saved configs)
    if not p:
        if dim_lower == "form name":
            return "form.name"
        if dim_lower == "form category":
            return "form.category"
        if dim_lower == "application status":
            return "form.applicationStatus"
        if dim_lower == "field abandonment":
            return "form.fieldAbandonment"
        if "validation error" in dim_lower:
            return "form.validationError"
        if dim_lower in ("keyword", "search keyword"):
            return SEARCH_KEYWORD
        if dim_lower in ("search term", "search_term"):
            return "search_term"
        if dim_lower in ("page name", "pagename"):
            return "pageInfo.name"
        return None

    # Normalize old "searches.*" payloads to canonical search.keyword
    pl = p.lower()
    if pl.startswith("searches."):
        return SEARCH_KEYWORD
    if pl in ("searches.withresult", "searches.withoutresult", "searches.resultclick"):
        return SEARCH_KEYWORD

    if dim_lower in ("page name", "pagename") and pl in {
        "page.pagename",
        "page.page_name",
        "page.name",
    }:
        return "pageInfo.name"

    # Accept as-is (case-sensitive)
    return p


def build_gtm_event_definitions_from_project_data(project_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Build GTM deploy event definitions from saved Define Goals structure (ProjectCompleteDetailsDB.project_data).

    Output format matches the deploy engine:
      [{ "event_name": "<dataLayer event>", "parameters": { "<ga4Param>": "<dataLayer.path>" }}, ...]
    """
    if not isinstance(project_data, dict):
        return []

    goals = project_data.get("goals") or []
    if not isinstance(goals, list):
        return []

    # event_name -> parameters map
    merged: Dict[str, Dict[str, str]] = {}

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        kpi_categories = goal.get("kpi_categories") or []
        if not isinstance(kpi_categories, list):
            continue

        for cat in kpi_categories:
            if not isinstance(cat, dict):
                continue
            kpis = cat.get("kpis") or []
            if not isinstance(kpis, list):
                continue

            for kpi in kpis:
                if not isinstance(kpi, dict):
                    continue

                # Collect dimension->data layer paths (treated as event parameters for this KPI's events)
                params_for_kpi: Dict[str, str] = {}
                dimensions = kpi.get("dimensions") or []
                if isinstance(dimensions, list):
                    for dim in dimensions:
                        if not isinstance(dim, dict):
                            continue
                        dim_name = dim.get("dimension_name") or dim.get("name") or ""
                        param_name = to_ga4_param_name(str(dim_name))
                        if not param_name:
                            continue
                        evars = dim.get("evars") or []
                        dl_path: Optional[str] = None
                        if isinstance(evars, list):
                            # Prefer the first eVar path for this dimension (current UI model)
                            for ev in evars:
                                if not isinstance(ev, dict):
                                    continue
                                dl_path = coerce_first_path(
                                    ev.get("data_layer_path") or ev.get("datalayer_path")
                                )
                                if dl_path:
                                    break
                        dl_path = _normalize_datalayer_path(dl_path, dimension_name=str(dim_name))
                        if dl_path:
                            params_for_kpi.setdefault(param_name, dl_path)

                metrics = kpi.get("metrics") or []
                if not isinstance(metrics, list):
                    continue

                for metric in metrics:
                    if not isinstance(metric, dict):
                        continue
                    events = metric.get("events") or []
                    if not isinstance(events, list):
                        continue

                    for ev in events:
                        if not isinstance(ev, dict):
                            continue
                        # Primary: explicit data layer event name saved from Define Goals UI.
                        event_name = (
                            ev.get("datalayer_event_name")
                            or ev.get("event_datalayer_event_name")
                            or ev.get("eventName")
                            or ev.get("event_name")
                            or ev.get("name")
                        )
                        event_name = str(event_name or "").strip()
                        if not event_name:
                            continue

                        cell = merged.setdefault(event_name, {})
                        for pn, path in params_for_kpi.items():
                            if pn and path:
                                cell.setdefault(pn, path)

    out: List[Dict[str, Any]] = []
    for ev_name in sorted(merged.keys(), key=lambda s: s.lower()):
        out.append({"event_name": ev_name, "parameters": dict(merged[ev_name])})
    return out


def _path_tail(path: str) -> str:
    parts = [segment for segment in str(path or "").split(".") if segment]
    return parts[-1] if parts else ""


def build_gtm_event_definitions_from_heal_rows(heal_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Build GTM event definitions from prescriptive heal row contracts.

    This is a fallback path used when Define Goals scoped data is empty but
    Auto Heal rows include expected contracts.
    """
    if not isinstance(heal_rows, list):
        return []

    merged: Dict[str, Dict[str, str]] = {}
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        contract = row.get("expected_contract")
        if not isinstance(contract, dict):
            continue
        platform = str(contract.get("platform") or "").strip().lower()
        if platform != "gtm":
            continue

        filter_key = str(contract.get("interaction_filter_key") or "").strip().lower()
        event_name = str(contract.get("datalayer_event_name") or "").strip()
        # Feedback/toast must keep their own event name. Define Goals often stamps
        # ``cta_click`` on these rows; using that would skip toast trigger/GA4 tag
        # creation and only update the click_source inject (never fires on appear).
        if filter_key in GTM_FEEDBACK_INTERACTION_FILTER_KEYS:
            event_name = filter_key
        if filter_key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
            event_name = filter_key
        if filter_key in GTM_HOVER_INTERACTION_FILTER_KEYS:
            event_name = filter_key
        if filter_key in GTM_FORM_START_INTERACTION_FILTER_KEYS:
            # Audit + DevTools expect camelCase formStart (not form_start).
            if (
                not event_name
                or event_name.lower().replace("_", "").replace(" ", "") == "formstart"
            ):
                event_name = "formStart"
        if not event_name:
            # Legacy GTM scroll/auth blueprints left datalayer_event_name empty.
            trigger = str(contract.get("event_trigger_type") or "").strip().lower()
            if trigger == "scroll" or "scroll" in filter_key:
                event_name = "scroll"
            elif filter_key in GTM_AUTH_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_FORM_START_INTERACTION_FILTER_KEYS:
                event_name = "formStart"
            elif filter_key in GTM_SEARCH_INTERACTION_FILTER_KEYS:
                event_name = "search"
            elif filter_key in GTM_INPUT_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_SELECTION_CLICK_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_SELECTION_CHANGE_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_NAVIGATION_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_POPUP_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_HOVER_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_MEDIA_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            elif filter_key in GTM_GESTURE_INTERACTION_FILTER_KEYS:
                event_name = filter_key
            else:
                continue
        cell = merged.setdefault(event_name, {})
        if filter_key in GTM_SEARCH_INTERACTION_FILTER_KEYS:
            # Ensure GA4 recommended search_term is always present for search heals.
            cell.setdefault("search_term", "search_term")
        if (
            filter_key in GTM_FORM_START_INTERACTION_FILTER_KEYS
            or str(event_name).lower().replace("_", "") == "formstart"
        ):
            cell.setdefault("form_id", "form_id")
            cell.setdefault("form_name", "form_name")

        for mapping in contract.get("dimension_mappings") or []:
            if not isinstance(mapping, dict):
                continue
            raw_name = str(mapping.get("name") or "").strip()
            dl_path = coerce_first_path(mapping.get("data_layer_path"))
            dl_path = _normalize_datalayer_path(dl_path, dimension_name=raw_name)
            if not dl_path:
                continue
            # GA4 recommended scroll param must stay snake_case on the collect hit.
            if str(dl_path).strip().lower() in {"percent_scrolled", "scroll.percent"}:
                param_name = "percent_scrolled"
                dl_path = "percent_scrolled"
            elif str(dl_path).strip().lower() in {
                "search_term",
                "search.keyword",
                "searchterm",
                "keyword",
            }:
                param_name = "search_term"
                dl_path = "search_term"
            else:
                param_name = to_ga4_param_name(raw_name) or to_ga4_param_name(_path_tail(dl_path))
            if param_name:
                cell.setdefault(param_name, dl_path)

        for required_path in contract.get("required_field_paths") or []:
            path = _normalize_datalayer_path(coerce_first_path(required_path))
            if not path:
                continue
            if str(path).strip().lower() in {"percent_scrolled", "scroll.percent"}:
                param_name = "percent_scrolled"
                path = "percent_scrolled"
            elif str(path).strip().lower() in {
                "search_term",
                "search.keyword",
                "searchterm",
                "keyword",
            }:
                param_name = "search_term"
                path = "search_term"
            else:
                param_name = to_ga4_param_name(_path_tail(path))
            if param_name:
                cell.setdefault(param_name, path)

    out: List[Dict[str, Any]] = []
    for ev_name in sorted(merged.keys(), key=lambda s: s.lower()):
        out.append({"event_name": ev_name, "parameters": dict(merged[ev_name])})
    return out

