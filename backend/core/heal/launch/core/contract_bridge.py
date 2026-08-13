"""Universal Tracking Contract integration for Adobe Launch Auto Heal.

Maps prescriptive ``expected_contract`` payloads on heal rows to Define Goals
metrics and Launch Send Beacon intent per
``docs/tracking-discovery/11-Universal-Contract-Logic.md`` §6.1.
"""

from __future__ import annotations

import copy
import hashlib
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.platform.launch.trigger_types import canonicalize_trigger_type
from core.contract.goal_generator import (
    SOURCE_BLUEPRINT_GENERATED,
    contract_from_dict,
    generate_from_contract_dicts,
)
from core.heal.launch.core.launch_rule_scope import stamp_heal_rule_scope_on_metric
from core.heal.launch.core.gap_resolver import (
    GapCode,
    HealFixAction,
    Platform,
    ResolveContext,
    resolve_heal_actions,
)
from core.contract.generator import TrackingContract



LABEL_PAGE_LOAD = "Page Load"

# Fields preserved when normalizing heal rows from the client.
HEAL_ROW_CONTRACT_FIELDS = (
    "scenario_id",
    "category",
    "scenario_title",
    "row_key",
    "storage_key",
    "audit_session_id",
    "audit_id",
    "discovery_id",
    "source_url",
    "url",
    "interaction_filter_key",
    "gap_code",
    "expected_contract",
    "observed_contract",
    "contract_provenance",
    "element_context",
    "element_metadata",
    "prescriptive_mode",
    "status",
    # Phase 2 trigger-mode decision inputs.
    "trigger_mode",
    "duplicate_risk_preflight",
    "event_name_approved",
    "observed_pushes_ambiguous",
    "data_layer_namespace",
)


def read_expected_contract(row: Dict[str, Any]) -> Optional[TrackingContract]:
    """Read ``expected_contract`` from a heal row or nested element metadata."""
    if not isinstance(row, dict):
        return None
    raw = row.get("expected_contract")
    if not raw or not isinstance(raw, dict):
        meta = row.get("element_metadata")
        if isinstance(meta, dict):
            raw = meta.get("expected_contract")
    if not raw or not isinstance(raw, dict):
        return None
    return contract_from_dict(raw)


def read_contract_with_row_identity(row: Dict[str, Any]) -> Optional[TrackingContract]:
    """Read the row contract, backfilling discovery/scenario identity from the row."""
    contract = read_expected_contract(row)
    if contract is None:
        return None
    # Prefer identity stamped on the heal row when the contract payload omitted it.
    if not contract.discovery_id:
        meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
        discovery_id = str(
            row.get("discovery_id") or meta.get("discovery_id") or ""
        ).strip()
        if discovery_id:
            contract.discovery_id = discovery_id
    if not contract.scenario_id:
        scenario_id = str(row.get("scenario_id") or "").strip()
        if scenario_id:
            contract.scenario_id = scenario_id
    return contract


def extract_contracts_from_heal_rows(
    heal_rows: List[Dict[str, Any]],
) -> List[TrackingContract]:
    """Dedupe tracking contracts attached to heal rows.

    Sibling click rows that share subtype/event but carry distinct discovery or
    scenario identity are preserved so each element can receive its own rule.
    """
    contracts: List[TrackingContract] = []
    seen: Set[Tuple[str, str, str, str, str]] = set()
    for row in heal_rows:
        contract = read_contract_with_row_identity(row)
        if contract is None:
            continue
        key = _contract_dedupe_key(contract)
        if key in seen:
            continue
        seen.add(key)
        contracts.append(contract)
    return contracts


def normalize_heal_row(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Preserve contract-aware heal row fields from client payloads."""
    scenario_id = str(item.get("scenario_id") or "").strip()
    if not scenario_id:
        return None
    row: Dict[str, Any] = {"scenario_id": scenario_id}
    for field in HEAL_ROW_CONTRACT_FIELDS:
        if field == "scenario_id":
            continue
        if field not in item:
            continue
        value = item.get(field)
        if value is None:
            continue
        if field in {"expected_contract", "observed_contract"} and not isinstance(value, dict):
            continue
        row[field] = value
    return ensure_heal_row_inject_prerequisites(row)


def element_context_from_heal_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve element context for beacon decisions and Launch click selectors."""
    context: Dict[str, Any] = {}
    explicit = row.get("element_context")
    if isinstance(explicit, dict):
        context.update(explicit)
    meta = row.get("element_metadata")
    if isinstance(meta, dict):
        nested = meta.get("element_context")
        if isinstance(nested, dict):
            for key, value in nested.items():
                if value not in (None, "") and key not in context:
                    context[key] = value
        for key in (
            "tag",
            "tag_name",
            "href",
            "selector",
            "selector_source",
            "selector_unique",
            "class",
            "placement_id",
            "parent_container",
            "text",
            "control_label",
            "id",
            "data_attrs",
        ):
            value = meta.get(key)
            if value not in (None, "") and key not in context:
                context[key] = value
    element = row.get("element")
    if isinstance(element, dict):
        for key, value in element.items():
            if value not in (None, "") and key not in context:
                context[key] = value
    return context


def _filter_key_from_scenario_title(row: Dict[str, Any]) -> str:
    """Map opaque scenario ids (e.g. scenario_23) via title/category to a blueprint key."""
    title = str(row.get("scenario_title") or row.get("title") or "").strip().lower()
    category = str(row.get("category") or "").strip().lower()
    haystack = f"{title} {category}".strip()
    if not haystack:
        return ""

    # Strip common platform prefixes so "Adobe Analytics Breadcrumb Navigation"
    # slugifies to breadcrumb_navigation.
    stripped = title
    for prefix in (
        "adobe analytics ",
        "adobe launch ",
        "aep web sdk ",
        "aep ",
        "gtm / ga4 ",
        "gtm ",
        "ga4 ",
    ):
        if stripped.startswith(prefix):
            stripped = stripped[len(prefix) :]
            break
    slug = re.sub(r"[^a-z0-9]+", "_", stripped).strip("_")
    known = _CLICK_LIKE_FILTER_KEYS | _SCROLL_LIKE_FILTER_KEYS | {
        "page_load",
        "hover_dropdown",
        "hover",
        "dropdown",
        "search",
        "form_start",
        "form_submit",
        "video_play_pause",
    }
    if slug in known:
        return slug

    # Phrase hints when slug is not an exact registry key.
    for needle, filter_key in (
        ("forgot password", "forgot_password"),
        ("password toggle", "password_toggle"),
        ("social login", "social_login"),
        ("otp verification", "otp_verification"),
        ("sign up", "signup"),
        ("signup", "signup"),
        ("log in", "login"),
        ("login", "login"),
        ("breadcrumb", "breadcrumb_navigation"),
        ("hamburger", "hamburger_menu"),
        ("pagination", "pagination"),
        ("sidebar", "sidebar_navigation"),
        ("anchor", "anchor_link_navigation"),
        ("menu navigation", "menu_navigation"),
        ("hover dropdown", "hover_dropdown"),
        ("dropdown", "dropdown"),
        ("button click", "button_click"),
        ("scroll depth", "scroll_depth"),
        ("page load", "page_load"),
        ("page view", "page_load"),
    ):
        if needle in haystack:
            return filter_key
    return ""


def _resolve_interaction_filter_key_for_row(row: Dict[str, Any]) -> str:
    """Resolve filter key for contract stamping (incl. CDP page_load suffixes)."""
    from core.heal.launch.core.scenario_registry import (
        derive_interaction_type,
        interaction_filter_key_for_scenario,
    )

    key = str(row.get("interaction_filter_key") or "").strip()
    if key:
        return key
    scenario_id = str(row.get("scenario_id") or "").strip()
    key = interaction_filter_key_for_scenario(scenario_id)
    if key:
        return key

    meta = row.get("element_metadata")
    if not isinstance(meta, dict):
        meta = row.get("element_context") if isinstance(row.get("element_context"), dict) else {}
    if scenario_id or meta:
        try:
            from core.audit.interaction_filter_service import get_audit_interaction_filters

            resolved = get_audit_interaction_filters().resolve_filter_key(
                scenario_id,
                meta if isinstance(meta, dict) else {},
            )
            key = str(resolved or "").strip()
            if key:
                return key
        except Exception:
            pass

    sid = scenario_id.lower()
    for prefix in ("cdp_launch_", "cdp_aep_websdk_", "cdp_gtm_"):
        if sid.startswith(prefix):
            suffix = sid[len(prefix) :]
            # cdp_launch_breadcrumb_navigation_1 → breadcrumb_navigation
            stripped = re.sub(r"_\d+$", "", suffix)
            if stripped in {"page_load", "page_view", "pageload", "pageview"}:
                return "page_load"
            if stripped:
                return stripped
            break
    title_key = _filter_key_from_scenario_title(row)
    if title_key:
        return title_key
    if derive_interaction_type(row) == LABEL_PAGE_LOAD:
        return "page_load"
    return ""


def _expected_push_from_event_and_paths(
    event_name: str,
    paths: List[str],
) -> Dict[str, Any]:
    """Build a skeletal expected push so Launch mapping has event + path shape."""
    push: Dict[str, Any] = {"event": event_name}
    for path in paths:
        parts = [part for part in str(path or "").split(".") if part.strip()]
        if not parts:
            continue
        cursor: Dict[str, Any] = push
        for part in parts[:-1]:
            nested = cursor.get(part)
            if not isinstance(nested, dict):
                nested = {}
                cursor[part] = nested
            cursor = nested
        leaf = parts[-1]
        if leaf not in cursor:
            cursor[leaf] = ""
    return push


def _trigger_and_beacon_for_spec(
    spec: Dict[str, Any],
    filter_key: str,
) -> Tuple[str, str]:
    from core.heal.launch.core.scenario_registry import derive_metric_interaction_type
    from core.platform.launch.trigger_types import PAGELOAD_CANONICAL

    trigger_types = spec.get("trigger_types") or set()
    metric_interaction = derive_metric_interaction_type(spec)
    filter = str(filter_key or "").strip().lower()
    if (
        PAGELOAD_CANONICAL in trigger_types
        or bool(spec.get("has_pageload_trigger"))
        or filter == "page_load"
        or metric_interaction == LABEL_PAGE_LOAD
    ):
        return LABEL_PAGE_LOAD, "page"
    if metric_interaction == "Form":
        return "Focus", "link"
    if metric_interaction == "Scroll" or "scroll" in filter:
        return "Scroll", "link"
    if metric_interaction == "Hover" or "hover" in filter:
        return "Hover", "link"
    return "Click", "link"


def _dimension_mappings_from_metric_spec(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    from core.contract.payload_path_resolver import paths_to_dimension_mappings

    paths = [str(p).strip() for p in (spec.get("event_paths") or []) if str(p).strip()]
    mappings = paths_to_dimension_mappings(paths)

    # Prefer explicit eVar names from the metric when present.
    metric = spec.get("metric") if isinstance(spec.get("metric"), dict) else {}
    evar_by_path: Dict[str, str] = {}
    for event in metric.get("events") or []:
        if not isinstance(event, dict):
            continue
        for evar in event.get("evars") or []:
            if not isinstance(evar, dict):
                continue
            name = str(evar.get("evar_name") or evar.get("name") or "").strip()
            raw_paths = evar.get("data_layer_path") or evar.get("datalayer_path") or []
            if isinstance(raw_paths, str):
                raw_paths = [raw_paths]
            for path in raw_paths:
                text = str(path or "").strip()
                if text and name:
                    evar_by_path[text] = name
    if evar_by_path:
        for mapping in mappings:
            path = str(mapping.get("data_layer_path") or "").strip()
            if path in evar_by_path:
                mapping["name"] = evar_by_path[path]
    return mappings


def contract_dict_from_metric_spec(
    spec: Dict[str, Any],
    row: Dict[str, Any],
    *,
    audit_id: Any = None,
    audit_session_id: str = "",
) -> Optional[Dict[str, Any]]:
    """Build a define_goals expected_contract dict from a matched metric spec."""
    if not isinstance(spec, dict) or not isinstance(row, dict):
        return None
    event_name = str(spec.get("event_name") or "").strip()
    if not event_name:
        return None

    from core.contract.payload_path_resolver import infer_datalayer_root
    from core.contract.provenance import build_define_goals_provenance

    filter_key = _resolve_interaction_filter_key_for_row(row)
    if not filter_key:
        return None

    paths = [str(p).strip() for p in (spec.get("event_paths") or []) if str(p).strip()]
    expected_push = _expected_push_from_event_and_paths(event_name, paths)
    root = infer_datalayer_root(paths, expected_push)
    trigger_label, beacon_type = _trigger_and_beacon_for_spec(spec, filter_key)
    platform = str(row.get("platform") or "adobe_launch").strip() or "adobe_launch"
    scenario_id = str(row.get("scenario_id") or "").strip()
    provenance = build_define_goals_provenance(
        audit_id=audit_id if audit_id is not None else row.get("audit_id"),
        audit_session_id=audit_session_id
        or str(row.get("audit_session_id") or ""),
        scenario_id=scenario_id,
        row_key=str(row.get("row_key") or row.get("storage_key") or ""),
        source_url=str(row.get("source_url") or ""),
        interaction_filter_key=filter_key,
        metric_name=str(spec.get("metric_name") or ""),
        metric_selection_key=str(spec.get("selection_key") or ""),
    )
    return {
        "interaction_filter_key": filter_key,
        "platform": platform,
        "expected_datalayer_push": expected_push,
        "datalayer_event_name": event_name,
        "datalayer_root": root,
        "event_trigger_type": trigger_label,
        "beacon_type": beacon_type,
        "dimension_mappings": _dimension_mappings_from_metric_spec(spec),
        "required_field_paths": list(paths),
        "scenario_id": scenario_id or None,
        "coarse_interaction": str(row.get("category") or "").strip() or None,
        "issue_types": (
            [str(row.get("category"))]
            if str(row.get("category") or "").strip()
            else []
        ),
        "provenance": provenance,
    }


def stamp_define_goals_contract_on_heal_row(
    row: Dict[str, Any],
    define_goal_specs: List[Dict[str, Any]],
    *,
    audit_id: Any = None,
    audit_session_id: str = "",
) -> Dict[str, Any]:
    """Attach expected_contract from a matched Define Goals metric when missing."""
    if not isinstance(row, dict):
        return row
    if read_expected_contract(row) is not None:
        return row
    if not define_goal_specs:
        return row

    from core.heal.launch.core.metrics_matcher import find_matching_metric_for_row

    matched = find_matching_metric_for_row(define_goal_specs, row)
    if not matched:
        return row
    contract = contract_dict_from_metric_spec(
        matched,
        row,
        audit_id=audit_id,
        audit_session_id=audit_session_id,
    )
    if not contract:
        return row

    enriched = dict(row)
    enriched["interaction_filter_key"] = contract["interaction_filter_key"]
    enriched["expected_contract"] = contract
    enriched["contract_provenance"] = dict(contract.get("provenance") or {})
    if not str(enriched.get("gap_code") or "").strip():
        enriched["gap_code"] = "missing_tracking"
    return ensure_heal_row_inject_prerequisites(enriched)


_CLICK_LIKE_FILTER_KEYS = frozenset(
    {
        "button_click",
        "card_click",
        "text_link",
        "cta",
        "click_to_top",
        "click_phone",
        "click_whatsapp",
        "logo_home",
        "image_click",
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
        "tabs",
        "filters",
        "category_selection",
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
        "tooltip",
        "side_drawer",
        "fullscreen_overlay",
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)


_SCROLL_LIKE_FILTER_KEYS = frozenset(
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


def _default_heal_gap_code_for_row(row: Dict[str, Any]) -> Optional[str]:
    """Infer inject-oriented gap_code when audit rows omitted it."""
    contract = read_expected_contract(row)
    filter_key = str(
        row.get("interaction_filter_key")
        or (contract.interaction_filter_key if contract else "")
        or ""
    ).strip().lower()
    if filter_key == "exit_link":
        return "exit_link"
    trigger = str((contract.event_trigger_type if contract else "") or "").strip().lower()
    has_dl_event = bool(
        str((contract.datalayer_event_name if contract else "") or "").strip()
    )
    scroll_like = (
        filter_key in _SCROLL_LIKE_FILTER_KEYS
        or "scroll" in filter_key
        or trigger == "scroll"
    )
    if has_dl_event and (
        filter_key in _CLICK_LIKE_FILTER_KEYS or trigger == "click" or scroll_like
    ):
        return "missing_datalayer"
    if filter_key in _CLICK_LIKE_FILTER_KEYS or trigger in {
        "click",
        "mouseover",
        "focus",
        "change",
    }:
        return "missing_tracking"
    if scroll_like:
        return "missing_tracking"
    return None


def _ensure_cdp_selector_metadata(row: Dict[str, Any]) -> Dict[str, Any]:
    """Backfill heal CSS selector metadata for CDP audit rows."""
    from core.heal.launch.core.launch_rule_scope import (
        element_id_selector,
        is_audit_stamp_selector,
        resolve_production_selectors_from_element,
    )

    meta = row.get("element_metadata")
    if not isinstance(meta, dict):
        return row
    enriched = dict(row)
    element = dict(meta)

    # Prefer a real HTML id over audit stamps or weak aria-label/title fallbacks.
    id_sel = element_id_selector(element)
    if id_sel:
        element["selector"] = id_sel
        element["selector_unique"] = True
        element["selector_source"] = "element_id"
        element.pop("selector_candidates", None)
        enriched["element_metadata"] = element
        return enriched

    selector = str(element.get("selector") or "").strip()
    if selector and is_audit_stamp_selector(selector):
        production = resolve_production_selectors_from_element(element)
        if production:
            element["selector"] = production[0]
            element["selector_unique"] = len(production) == 1
            element["selector_source"] = "production_fallback"
            if len(production) > 1:
                element["selector_candidates"] = production
            enriched["element_metadata"] = element
            return enriched
        element.pop("selector", None)
        element.pop("selector_unique", None)
        enriched["element_metadata"] = element
        selector = ""

    if selector:
        if element.get("selector_unique") is None and str(
            element.get("engine") or ""
        ).strip() == "nodriver_cdp":
            element["selector_unique"] = True
            element.setdefault("selector_source", "cdp_stamp")
        enriched["element_metadata"] = element
        return enriched

    tag = str(element.get("tag") or "").strip().lower()
    href = str(element.get("href") or "").strip()
    if tag == "a" and href and href not in {"#", "#top"}:
        escaped_href = href.replace("\\", "\\\\").replace('"', '\\"')
        element["selector"] = f'a[href="{escaped_href}"]'
        element["selector_unique"] = False
        element.setdefault("selector_source", "href_fallback")
        enriched["element_metadata"] = element
    return enriched


def ensure_heal_row_inject_prerequisites(row: Dict[str, Any]) -> Dict[str, Any]:
    """Stamp gap_code and selector metadata required for Launch inject heals."""
    if not isinstance(row, dict):
        return row
    enriched = _ensure_cdp_selector_metadata(dict(row))
    if not str(enriched.get("gap_code") or "").strip():
        gap_code = _default_heal_gap_code_for_row(enriched)
        if gap_code:
            enriched["gap_code"] = gap_code
    return enriched


def _contract_ready_for_inject(contract: Optional[TrackingContract]) -> bool:
    """Inject needs event name + root + at least one nested required field path."""
    if contract is None:
        return False
    root = str(contract.datalayer_root or "").strip()
    event = str(contract.datalayer_event_name or "").strip()
    paths = [
        str(path).strip()
        for path in (contract.required_field_paths or [])
        if str(path).strip()
    ]
    if not event or not root:
        return False
    # Root-only paths like ["clickInteraction"] are not enough for Launch mapping.
    return any("." in path for path in paths)


def _raw_contract_ready_for_inject(raw: Any) -> bool:
    """Same inject-completeness check against a raw expected_contract dict."""
    if not isinstance(raw, dict):
        return False
    root = str(raw.get("datalayer_root") or "").strip()
    event = str(raw.get("datalayer_event_name") or "").strip()
    paths = [
        str(path).strip()
        for path in (raw.get("required_field_paths") or [])
        if str(path).strip()
    ]
    if not event or not root:
        return False
    return any("." in path for path in paths)


def _repair_incomplete_expected_contract(
    raw: Dict[str, Any],
    *,
    filter_key: str = "",
    row: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Fill datalayer_root + leaf required paths from the prescription push.

    Audit rows often ship ``clickInteraction`` nested pushes without
    ``datalayer_root`` / dotted ``required_field_paths``, which blocks inject as
    ``payload_contract_incomplete``. This repair does not need the blueprint DB.
    """
    from core.contract.payload_path_resolver import (
        extract_leaf_paths,
        infer_datalayer_root,
    )
    from core.contract.provenance import build_blueprint_structural_provenance

    repaired = dict(raw)
    push = repaired.get("expected_datalayer_push")
    push = dict(push) if isinstance(push, dict) else {}
    event = str(repaired.get("datalayer_event_name") or push.get("event") or "").strip()
    if event and not str(repaired.get("datalayer_event_name") or "").strip():
        repaired["datalayer_event_name"] = event

    paths = extract_leaf_paths(push)
    root = str(repaired.get("datalayer_root") or "").strip()
    if not root:
        root = infer_datalayer_root(paths, push)
    if not root and event and isinstance(push.get(event), dict):
        root = event
    if root:
        repaired["datalayer_root"] = root

    leaf_paths = [path for path in paths if "." in path]
    if root:
        under_root = [
            path
            for path in leaf_paths
            if path == root or path.startswith(f"{root}.")
        ]
        if under_root:
            leaf_paths = under_root
    if leaf_paths:
        repaired["required_field_paths"] = leaf_paths
    elif root and event:
        # Minimal usable shape when the push only nested empty objects.
        repaired["required_field_paths"] = [f"{root}.label", f"{root}.category"]

    if filter_key and not str(repaired.get("interaction_filter_key") or "").strip():
        repaired["interaction_filter_key"] = filter_key

    if not str(repaired.get("platform") or "").strip():
        repaired["platform"] = "adobe_launch"

    provenance = repaired.get("provenance")
    source = (
        str((provenance or {}).get("contract_source") or "").strip()
        if isinstance(provenance, dict)
        else ""
    )
    if source in {"", "legacy_unverified"}:
        row = row if isinstance(row, dict) else {}
        repaired["provenance"] = build_blueprint_structural_provenance(
            audit_id=row.get("audit_id"),
            audit_session_id=str(row.get("audit_session_id") or ""),
            scenario_id=str(row.get("scenario_id") or "").strip(),
            row_key=str(row.get("row_key") or row.get("storage_key") or ""),
            source_url=str(row.get("source_url") or row.get("url") or ""),
            interaction_filter_key=str(
                repaired.get("interaction_filter_key") or filter_key or ""
            ),
        )
    return repaired


def _seed_element_from_incomplete_contract(
    element: Dict[str, Any],
    contract: TrackingContract,
) -> Dict[str, Any]:
    """Preserve prescription labels when replacing an incomplete audit contract."""
    seeded = dict(element or {})
    push = contract.expected_datalayer_push
    push = push if isinstance(push, dict) else {}
    root = str(contract.datalayer_root or "").strip()
    event = str(contract.datalayer_event_name or push.get("event") or "").strip()
    nested = push.get(root) if root else None
    if not isinstance(nested, dict):
        nested = push.get(event) if event else None
    nested = nested if isinstance(nested, dict) else {}
    label = str(
        push.get("label")
        or nested.get("label")
        or push.get("element")
        or nested.get("element")
        or ""
    ).strip()
    if label:
        seeded.setdefault("text", label)
        seeded.setdefault("control_label", label)
    category = str(
        push.get("category") or nested.get("category") or ""
    ).strip()
    if category:
        seeded.setdefault("category", category)
    return seeded


def ensure_expected_contract_on_heal_row(
    row: Dict[str, Any],
    *,
    platform: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach ``expected_contract`` for heal deploy.

    Prefer site-observed pushes when present. Keep an existing contract only when
    it is inject-complete (event + root + nested required paths). Incomplete
    legacy prescriptions are repaired from the push shape and/or replaced from
    the tracking blueprint so Auto Heal is not blocked as
    ``payload_contract_incomplete``.
    """
    if not isinstance(row, dict):
        return row

    from core.contract.goal_generator_from_observed import (
        apply_site_observed_to_heal_row,
        _read_observed_pushes,
        _resolve_row_platform,
    )

    # Site evidence wins when the click already pushed a data-layer event.
    if _read_observed_pushes(row):
        observed = apply_site_observed_to_heal_row(row)
        if _raw_contract_ready_for_inject(observed.get("expected_contract")):
            return observed
        # Observed path did not yield an inject-complete contract — continue.
        row = observed

    raw_contract = row.get("expected_contract")
    existing = read_expected_contract(row)
    if _contract_ready_for_inject(existing) or _raw_contract_ready_for_inject(raw_contract):
        return row

    filter_key = _resolve_interaction_filter_key_for_row(row)
    if not filter_key and existing is not None:
        filter_key = str(existing.interaction_filter_key or "").strip()
    if not filter_key and isinstance(raw_contract, dict):
        filter_key = str(raw_contract.get("interaction_filter_key") or "").strip()

    from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH
    from core.contract.generator import generate_contract

    plat = (
        str(platform or "").strip()
        or _resolve_row_platform(row)
        or PLATFORM_ADOBE_LAUNCH
    )
    element = element_context_from_heal_row(row)
    if existing is not None:
        element = _seed_element_from_incomplete_contract(element, existing)
    elif isinstance(raw_contract, dict):
        push = raw_contract.get("expected_datalayer_push")
        if isinstance(push, dict):
            nested = push.get(str(raw_contract.get("datalayer_event_name") or "").strip())
            nested = nested if isinstance(nested, dict) else {}
            label = str(push.get("label") or nested.get("label") or "").strip()
            if label:
                element.setdefault("text", label)
                element.setdefault("control_label", label)

    discovery_id = str(row.get("discovery_id") or "").strip() or None
    if not discovery_id and existing is not None:
        discovery_id = str(existing.discovery_id or "").strip() or None

    contract = None
    if filter_key:
        contract = generate_contract(
            filter_key,
            plat,
            element,
            discovery_id=discovery_id,
        )

    if contract is not None:
        scenario_id = str(row.get("scenario_id") or "").strip()
        if scenario_id and not str(contract.scenario_id or "").strip():
            contract.scenario_id = scenario_id

        from core.contract.provenance import build_blueprint_structural_provenance

        provenance = build_blueprint_structural_provenance(
            audit_id=row.get("audit_id"),
            audit_session_id=str(row.get("audit_session_id") or ""),
            scenario_id=scenario_id,
            row_key=str(row.get("row_key") or row.get("storage_key") or ""),
            source_url=str(row.get("source_url") or row.get("url") or ""),
            interaction_filter_key=filter_key,
        )
        contract.provenance = provenance
        enriched = dict(row)
        enriched["expected_contract"] = contract.to_api_dict()
        enriched["contract_provenance"] = dict(provenance)
        enriched["interaction_filter_key"] = filter_key
        return enriched

    # Blueprint invent unavailable — repair the prescription push in place.
    if isinstance(raw_contract, dict):
        repaired = _repair_incomplete_expected_contract(
            raw_contract,
            filter_key=filter_key,
            row=row,
        )
        if _raw_contract_ready_for_inject(repaired):
            enriched = dict(row)
            enriched["expected_contract"] = repaired
            enriched["contract_provenance"] = dict(repaired.get("provenance") or {})
            if filter_key:
                enriched["interaction_filter_key"] = filter_key
            return enriched

    return row


def stamp_heal_rows_for_platform(
    rows: Any,
    *,
    platform: str,
) -> List[Dict[str, Any]]:
    """Normalize + invent/repair expected contracts for Launch / GTM / AEP heal rows.

    Shared entry point so Auto Heal does not hit incomplete-contract or missing
    filter-key failures differently per platform.
    """
    plat = str(platform or "").strip() or "adobe_launch"
    stamped: List[Dict[str, Any]] = []
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        normalized = normalize_heal_row(item)
        if not normalized:
            scenario_id = str(item.get("scenario_id") or "").strip()
            if not scenario_id:
                continue
            normalized = {
                "scenario_id": scenario_id,
                "category": str(item.get("category") or "").strip(),
                "scenario_title": str(item.get("scenario_title") or "").strip(),
                "row_key": str(item.get("row_key") or "").strip(),
                "storage_key": str(item.get("storage_key") or "").strip(),
                "interaction_filter_key": str(
                    item.get("interaction_filter_key") or ""
                ).strip(),
                "expected_contract": item.get("expected_contract"),
                "element_metadata": item.get("element_metadata"),
                "element_context": item.get("element_context"),
                "gap_code": item.get("gap_code"),
                "source_url": item.get("source_url") or item.get("url"),
                "audit_id": item.get("audit_id"),
                "audit_session_id": item.get("audit_session_id"),
                "event_name_approved": item.get("event_name_approved"),
                "data_layer_namespace": item.get("data_layer_namespace"),
            }
        # Preserve selection fields normalize may drop.
        for key in (
            "row_key",
            "storage_key",
            "interaction_filter_key",
            "category",
            "scenario_title",
            "expected_contract",
            "element_metadata",
            "element_context",
            "gap_code",
            "event_name_approved",
            "data_layer_namespace",
            "source_url",
        ):
            if key in item and normalized.get(key) in (None, "") and item.get(key) not in (None, ""):
                normalized[key] = item.get(key)
        stamped.append(
            ensure_heal_row_inject_prerequisites(
                ensure_expected_contract_on_heal_row(normalized, platform=plat)
            )
        )
    return stamped


def resolve_launch_beacon_intent(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Map a contract to Launch Send Beacon settings (§6.1 per-subtype table)."""
    trigger = canonicalize_trigger_type(contract.event_trigger_type) or ""
    if contract.beacon_type == "page" or trigger == "pageload":
        return {"beacon_type": "page", "link_type": None}

    element = element or {}
    tag = str(element.get("tag_name") or element.get("tag") or "").lower()
    href = element.get("href")

    if trigger == "scroll":
        return {"beacon_type": "link", "link_type": "o"}

    if tag == "a" and href:
        # Launch Send Beacon linkType must be o|d|e (not pe=lnk_o wire format).
        return {"beacon_type": "link", "link_type": "o"}

    return {"beacon_type": "link", "link_type": "o"}


def apply_launch_beacon_intent_to_metric(
    metric: Dict[str, Any],
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Stamp Launch beacon intent on a generated metric's primary event."""
    result = copy.deepcopy(metric)
    events = result.get("events") or []
    if not events:
        return result
    intent = resolve_launch_beacon_intent(contract, element)
    event = dict(events[0])
    event["beacon_type"] = intent["beacon_type"]
    if intent.get("link_type"):
        event["launch_link_type"] = intent["link_type"]
    events[0] = event
    result["events"] = events
    return result


def _contract_dedupe_key(contract: TrackingContract) -> Tuple[str, str, str, str, str]:
    return (
        str(contract.interaction_filter_key or "").strip().lower(),
        str(contract.datalayer_event_name or "").strip().lower(),
        "|".join(sorted(contract.required_field_paths or [])),
        str(contract.discovery_id or "").strip().lower(),
        str(contract.scenario_id or "").strip().lower(),
    )


def _metric_matches_contract(metric: Dict[str, Any], contract: TrackingContract) -> bool:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    filter_key = str(meta.get("interaction_filter_key") or "").strip().lower()
    contract_key = str(contract.interaction_filter_key or "").strip().lower()

    metric_discovery = str(meta.get("discovery_id") or "").strip().lower()
    contract_discovery = str(contract.discovery_id or "").strip().lower()
    metric_scenario = str(meta.get("scenario_id") or "").strip().lower()
    contract_scenario = str(contract.scenario_id or "").strip().lower()
    if metric_discovery or contract_discovery or metric_scenario or contract_scenario:
        if metric_discovery and contract_discovery and metric_discovery != contract_discovery:
            return False
        if metric_scenario and contract_scenario and metric_scenario != contract_scenario:
            return False
        if (metric_discovery and contract_discovery) or (metric_scenario and contract_scenario):
            return bool(contract_key and filter_key == contract_key) if filter_key else True

    if filter_key:
        # When the metric already carries a subtype key, never match another subtype
        # that shares the same datalayer event (e.g. phone vs WhatsApp both use
        # internalcampaignClick).
        return bool(contract_key and filter_key == contract_key)

    events = metric.get("events") or []
    for event in events:
        if not isinstance(event, dict):
            continue
        event_name = str(event.get("datalayer_event_name") or "").strip().lower()
        if event_name and event_name == str(contract.datalayer_event_name or "").strip().lower():
            return True
    return False


def _metric_contract_key(metric: Dict[str, Any]) -> Tuple[str, str, str]:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    filter_key = str(meta.get("interaction_filter_key") or "").strip().lower()
    selector = str(meta.get("element_selector") or "").strip()
    event_name = ""
    for event in metric.get("events") or []:
        if not isinstance(event, dict):
            continue
        event_name = str(event.get("datalayer_event_name") or "").strip().lower()
        if event_name:
            break
    return filter_key, event_name, selector


def _collect_patched_metrics(
    contract_goals: List[Dict[str, Any]],
) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    patched: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for goal in contract_goals:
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
                    key = _metric_contract_key(metric)
                    if key[0] or key[1]:
                        patched[key] = metric
    return patched


def merge_contract_goals_into_scoped_data(
    scoped_data: Dict[str, Any],
    heal_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Merge blueprint-generated goals from heal row contracts into scoped goals."""
    contracts = extract_contracts_from_heal_rows(heal_rows)
    if not contracts:
        return scoped_data

    rows_by_key: Dict[str, List[Dict[str, Any]]] = {}
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        # Same identity backfill as extract_contracts_from_heal_rows, otherwise the
        # dedupe keys diverge and metrics get stamped against an empty row (losing
        # gap_code / observed pushes for the trigger-mode decision).
        contract = read_contract_with_row_identity(row)
        if contract is None:
            continue
        rows_by_key.setdefault(_contract_dedupe_key(contract), []).append(row)

    generated = generate_from_contract_dicts(
        [contract.to_api_dict() for contract in contracts],
        dedupe=True,
    )
    contract_goals = generated.get("goals") or []
    if not contract_goals:
        return scoped_data

    contract_list = extract_contracts_from_heal_rows(heal_rows)
    for goal in contract_goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                patched_metrics: List[Dict[str, Any]] = []
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    matched_contract = next(
                        (c for c in contract_list if _metric_matches_contract(metric, c)),
                        None,
                    )
                    if matched_contract is None:
                        patched_metrics.append(metric)
                        continue
                    matching_rows = rows_by_key.get(
                        _contract_dedupe_key(matched_contract), []
                    ) or [{}]
                    for row in matching_rows:
                        element = element_context_from_heal_row(row)
                        patched = apply_launch_beacon_intent_to_metric(
                            copy.deepcopy(metric),
                            matched_contract,
                            element,
                        )
                        patched = stamp_heal_rule_scope_on_metric(
                            patched,
                            matched_contract,
                            element,
                            row,
                        )
                        patched_meta = (
                            dict(patched.get("metadata") or {})
                            if isinstance(patched.get("metadata"), dict)
                            else {}
                        )
                        scenario_id = str(row.get("scenario_id") or "").strip()
                        if scenario_id:
                            patched_meta["scenario_id"] = scenario_id
                        selector = str(patched_meta.get("element_selector") or "").strip()
                        if selector:
                            suffix = hashlib.sha1(
                                selector.encode("utf-8", "replace")
                            ).hexdigest()[:6]
                            base_name = str(
                                patched.get("metric_name") or "Click Interaction"
                            ).strip()
                            patched["metric_name"] = f"{base_name} [{suffix}]"
                        if patched_meta:
                            patched["metadata"] = patched_meta
                        patched_metrics.append(patched)
                kpi["metrics"] = patched_metrics

    patched_by_key = _collect_patched_metrics(contract_goals)
    result = copy.deepcopy(scoped_data)
    existing_goals = result.get("goals") or []
    if not isinstance(existing_goals, list) or not existing_goals:
        result["goals"] = contract_goals
        return result

    patched_by_base: Dict[Tuple[str, str], List[Tuple[Tuple[str, str, str], Dict[str, Any]]]] = {}
    for patched_key, patched_metric in patched_by_key.items():
        patched_by_base.setdefault(patched_key[:2], []).append(
            (patched_key, patched_metric)
        )

    replaced_keys: Set[Tuple[str, str, str]] = set()
    for goal in existing_goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                metrics: List[Dict[str, Any]] = []
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    key = _metric_contract_key(metric)
                    replacements = []
                    if key[2]:
                        replacement = patched_by_key.get(key)
                        if replacement is not None:
                            replacements = [(key, replacement)]
                    else:
                        replacements = patched_by_base.get(key[:2], [])
                    if replacements:
                        for replacement_key, replacement in replacements:
                            if replacement_key in replaced_keys:
                                continue
                            metrics.append(copy.deepcopy(replacement))
                            replaced_keys.add(replacement_key)
                    else:
                        metrics.append(metric)
                kpi["metrics"] = metrics

    missing_keys = set(patched_by_key.keys()) - replaced_keys
    if missing_keys:
        from core.heal.launch.core.metrics_matcher import upsert_metrics_into_goals

        for goal in contract_goals:
            if not isinstance(goal, dict):
                continue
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
                    metrics = [
                        copy.deepcopy(patched_by_key[_metric_contract_key(metric)])
                        for metric in (kpi.get("metrics") or [])
                        if isinstance(metric, dict)
                        and _metric_contract_key(metric) in missing_keys
                    ]
                    if not metrics:
                        continue
                    dimensions = [
                        dimension
                        for dimension in (kpi.get("dimensions") or [])
                        if isinstance(dimension, dict)
                    ]
                    upsert_metrics_into_goals(
                        existing_goals,
                        goal_name=str(goal.get("goal_name") or "Audit Prescription"),
                        category_name=category_name,
                        kpi_name=kpi_name,
                        metrics=metrics,
                        dimensions=dimensions,
                    )
                    for metric in metrics:
                        missing_keys.discard(_metric_contract_key(metric))

    result["goals"] = existing_goals
    return result


def _stamp_observed_goals_with_heal_scope(
    observed_goals: List[Dict[str, Any]],
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Attach listen-mode scope conditions/selectors to observed-only metrics.

    Observed goal generation historically omitted ``heal_condition_source``,
    which let unscoped ``clickInteraction`` listeners publish and fire on every
    site click. Stamp the same scope metadata contract goals already receive.
    """
    from core.heal.launch.core.metrics_matcher import _metric_interaction_filter_key

    rows_by_key: Dict[str, List[Dict[str, Any]]] = {}
    contract_list = extract_contracts_from_heal_rows(heal_rows)
    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        contract = read_contract_with_row_identity(row)
        if contract is None:
            continue
        rows_by_key.setdefault(_contract_dedupe_key(contract), []).append(row)

    if not contract_list:
        from core.contract.goal_generator_from_observed import (
            infer_contracts_from_heal_rows,
        )

        contract_list = list(infer_contracts_from_heal_rows(heal_rows) or [])
        for row in heal_rows:
            if not isinstance(row, dict):
                continue
            filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
            matched = next(
                (
                    c
                    for c in contract_list
                    if str(c.interaction_filter_key or "").strip().lower() == filter_key
                ),
                None,
            )
            if matched is not None:
                rows_by_key.setdefault(_contract_dedupe_key(matched), []).append(row)

    if not contract_list:
        return observed_goals

    stamped_goals = copy.deepcopy(observed_goals)
    for goal in stamped_goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                patched_metrics: List[Dict[str, Any]] = []
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    matched_contract = next(
                        (c for c in contract_list if _metric_matches_contract(metric, c)),
                        None,
                    )
                    if matched_contract is None:
                        # Fall back to filter-key match so phone/whatsapp still
                        # get family selectors + subtype conditions.
                        filter_key = _metric_interaction_filter_key(metric)
                        matched_contract = next(
                            (
                                c
                                for c in contract_list
                                if str(c.interaction_filter_key or "").strip().lower()
                                == filter_key
                            ),
                            None,
                        )
                    if matched_contract is None:
                        patched_metrics.append(metric)
                        continue
                    matching_rows = rows_by_key.get(
                        _contract_dedupe_key(matched_contract), []
                    ) or [{}]
                    for row in matching_rows:
                        element = element_context_from_heal_row(row)
                        patched = stamp_heal_rule_scope_on_metric(
                            copy.deepcopy(metric),
                            matched_contract,
                            element,
                            row,
                        )
                        patched_meta = (
                            dict(patched.get("metadata") or {})
                            if isinstance(patched.get("metadata"), dict)
                            else {}
                        )
                        scenario_id = str(row.get("scenario_id") or "").strip()
                        if scenario_id:
                            patched_meta["scenario_id"] = scenario_id
                        if patched_meta:
                            patched["metadata"] = patched_meta
                        patched_metrics.append(patched)
                kpi["metrics"] = patched_metrics
    return stamped_goals


def merge_observed_goals_into_scoped_data(
    scoped_data: Dict[str, Any],
    heal_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Merge goals inferred from observed datalayer_pushes on heal rows."""
    from core.heal.launch.core.metrics_matcher import count_metrics_in_goals
    from core.contract.goal_generator_from_observed import (
        generate_from_observed_heal_rows,
        heal_rows_have_observed_pushes,
    )

    if not heal_rows_have_observed_pushes(heal_rows):
        return scoped_data

    generated = generate_from_observed_heal_rows(heal_rows)
    observed_goals = _stamp_observed_goals_with_heal_scope(
        generated.get("goals") or [],
        heal_rows,
    )
    if not observed_goals:
        return scoped_data

    result = copy.deepcopy(scoped_data)
    existing_goals = result.get("goals") or []
    if not isinstance(existing_goals, list) or not existing_goals:
        result["goals"] = observed_goals
        return result

    if count_metrics_in_goals(existing_goals) == 0:
        result["goals"] = observed_goals
        return result

    from core.heal.launch.core.metrics_matcher import (
        collapse_goals_for_heal_deploy,
        upsert_metrics_into_goals,
    )

    for goal in observed_goals:
        if not isinstance(goal, dict):
            continue
        goal_name = str(goal.get("goal_name") or "Audit Prescription")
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
                metrics = [
                    metric for metric in (kpi.get("metrics") or []) if isinstance(metric, dict)
                ]
                if not metrics:
                    continue
                dimensions = [
                    dimension
                    for dimension in (kpi.get("dimensions") or [])
                    if isinstance(dimension, dict)
                ]
                upsert_metrics_into_goals(
                    existing_goals,
                    goal_name=goal_name,
                    category_name=category_name,
                    kpi_name=kpi_name,
                    metrics=metrics,
                    dimensions=dimensions,
                )

    result["goals"] = collapse_goals_for_heal_deploy(
        existing_goals,
        deploy_all_goals=False,
    )
    return result


def enrich_scoped_project_data_with_contracts(
    scoped_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Apply contract- and observed-evidence goals when heal rows carry evidence."""
    heal_context = heal_context or {}
    from core.heal.launch.core.scenario_registry import heal_rows_from_context

    # Always resolve through heal_rows_from_context so scenario_ids filter out
    # stray CTA/hover rows during infrastructure-only heals.
    heal_rows = heal_rows_from_context(heal_context)
    if not isinstance(heal_rows, list) or not heal_rows:
        return scoped_data

    platform = str(
        heal_context.get("platform")
        or heal_context.get("heal_platform")
        or heal_context.get("deploy_platform")
        or ""
    ).strip()

    normalized_rows = [
        ensure_expected_contract_on_heal_row(
            normalized,
            platform=platform or None,
        )
        for item in heal_rows
        if isinstance(item, dict) and (normalized := normalize_heal_row(item))
    ]
    if not normalized_rows:
        return scoped_data

    # Persist stamped contracts back onto heal_context so GTM/AEP fallbacks that
    # read heal_rows.expected_contract also see blueprint-generated metrics.
    heal_context["heal_rows"] = normalized_rows

    result = scoped_data
    if extract_contracts_from_heal_rows(normalized_rows):
        result = merge_contract_goals_into_scoped_data(result, normalized_rows)

    # Prefer site-observed pushes for goals whenever present (overrides stale
    # Define Goals event names like internalcampaignClick).
    from core.contract.goal_generator_from_observed import heal_rows_have_observed_pushes

    if heal_rows_have_observed_pushes(normalized_rows):
        return merge_observed_goals_into_scoped_data(result, normalized_rows)
    return result


def resolve_contract_heal_actions(
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Resolve per-row heal fix actions from contracts (for deploy plan metadata)."""
    actions: List[Dict[str, Any]] = []
    for row in heal_rows:
        contract = read_expected_contract(row)
        if contract is None:
            continue
        gap_raw = str(row.get("gap_code") or "").strip()
        if not gap_raw:
            continue
        try:
            gap_code = GapCode(gap_raw)
        except ValueError:
            continue
        filter_key = str(
            row.get("interaction_filter_key") or contract.interaction_filter_key or ""
        ).strip()
        if not filter_key:
            continue
        ctx = ResolveContext(
            interaction_filter_key=filter_key,
            gap_code=gap_code,
            expected_contract=contract,
            platform=Platform.LAUNCH,
            element_context=element_context_from_heal_row(row),
        )
        for action in resolve_heal_actions(ctx):
            actions.append(
                {
                    "row_key": row.get("row_key") or row.get("storage_key"),
                    "scenario_id": row.get("scenario_id"),
                    "action_type": action.action_type,
                    "priority": action.priority,
                    "payload": action.payload,
                    "rationale": action.rationale,
                }
            )
    return actions


def contract_runtime_proof_row(
    row: Dict[str, Any],
    contract: TrackingContract,
) -> Dict[str, Any]:
    """Build a runtime-proof contract from a tracking contract."""
    element = element_context_from_heal_row(row)
    intent = resolve_launch_beacon_intent(contract, element)
    associated_evars = [
        {
            "name": f"eVar{index}",
            "data_layer_path": [path],
        }
        for index, path in enumerate(contract.required_field_paths or [], start=1)
    ]
    for mapping in contract.dimension_mappings or []:
        if not isinstance(mapping, dict):
            continue
        path = str(mapping.get("data_layer_path") or "").strip()
        name = str(mapping.get("name") or "").strip()
        if path and name:
            associated_evars.append(
                {
                    "name": name,
                    "data_layer_path": [path],
                }
            )

    from core.heal.launch.core.launch_rule_scope import (
        HEAL_CORRELATION_FIELD,
        contract_prohibits_extra_payload_fields,
    )
    from core.heal.launch.core.trigger_mode import decide_trigger_mode

    trigger_decision = decide_trigger_mode(row, contract, element)

    profile_row = {
        "scenario_id": str(row.get("scenario_id") or contract.scenario_id or "").strip(),
        "category": str(row.get("category") or "").strip(),
        "interaction_filter_key": contract.interaction_filter_key,
    }
    proof_driver_key = ""
    proof_wait_ms = 500
    requires_data_layer = False
    try:
        from core.heal.launch.interactions.registry import get_profile_for_row

        profile = get_profile_for_row(profile_row)
        proof_driver_key = profile.proof_driver_key
        proof_wait_ms = profile.proof_wait_ms
        requires_data_layer = profile.requires_data_layer
    except (KeyError, ValueError):
        pass

    return {
        "storage_key": str(row.get("storage_key") or row.get("row_key") or "").strip(),
        "source_url": str(row.get("source_url") or row.get("url") or "").strip(),
        "scenario_id": str(row.get("scenario_id") or contract.scenario_id or "").strip(),
        "category": str(row.get("category") or "").strip(),
        "interaction_filter_key": contract.interaction_filter_key,
        "datalayer_event_name": contract.datalayer_event_name,
        "beacon_type": intent.get("beacon_type"),
        "launch_link_type": intent.get("link_type"),
        "required_field_paths": list(contract.required_field_paths or []),
        "associated_evars": associated_evars,
        "associated_props": [
            {
                "name": str(mapping.get("name") or "").strip(),
                "data_layer_path": [str(mapping.get("data_layer_path") or "").strip()],
            }
            for mapping in (contract.dimension_mappings or [])
            if isinstance(mapping, dict)
            and str(mapping.get("name") or "").strip().lower().startswith("prop")
            and str(mapping.get("data_layer_path") or "").strip()
        ],
        "element_context": element,
        "interaction_type": contract.coarse_interaction or "",
        "proof_driver_key": proof_driver_key,
        "proof_wait_ms": proof_wait_ms,
        "requires_data_layer_runtime": False,
        "trigger_mode": trigger_decision["trigger_mode"],
        "trigger_mode_reason": trigger_decision["trigger_mode_reason"],
        "heal_correlation_field": (
            HEAL_CORRELATION_FIELD
            if trigger_decision["trigger_mode"] == "inject"
            and not contract_prohibits_extra_payload_fields(contract)
            else None
        ),
        "contract_source": (
            contract.provenance.get("contract_source")
            if isinstance(contract.provenance, dict)
            else None
        )
        or SOURCE_BLUEPRINT_GENERATED,
        "contract_provenance": dict(contract.provenance),
    }


__all__ = [
    "HEAL_ROW_CONTRACT_FIELDS",
    "apply_launch_beacon_intent_to_metric",
    "contract_dict_from_metric_spec",
    "contract_runtime_proof_row",
    "element_context_from_heal_row",
    "enrich_scoped_project_data_with_contracts",
    "ensure_expected_contract_on_heal_row",
    "ensure_heal_row_inject_prerequisites",
    "merge_observed_goals_into_scoped_data",
    "extract_contracts_from_heal_rows",
    "merge_contract_goals_into_scoped_data",
    "normalize_heal_row",
    "read_expected_contract",
    "resolve_contract_heal_actions",
    "resolve_launch_beacon_intent",
    "stamp_define_goals_contract_on_heal_row",
    "stamp_heal_rows_for_platform",
]
