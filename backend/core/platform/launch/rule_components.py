"""Adobe Launch rule component builders for Set Variables and Send Beacon (Auto-Heal)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.platform.launch.trigger_types import (
    CUSTOM_LINK_TYPE,
    LINK_BEACON_TYPE,
    PAGE_BEACON_TYPE,
    beacon_type_for_canonical_trigger,
    canonicalize_trigger_type,
    is_pageload_trigger,
)
from core.contract.data_layer_globals import (
    NAMESPACE_DIGITAL_DATA,
    inject_push_source_pattern,
)


LABEL_PAGE_NAME = "page name"
LABEL_UNNAMED_RULE = "unnamed rule"
CORE_CONDITIONS_CUSTOM_CODE = "core::conditions::custom-code"

DELEGATE_DATALAYER_PUSH = "gcoe-adobe-client-data-layer::events::datalayer-push"
DELEGATE_SET_VARIABLES = "adobe-analytics::actions::set-variables"
DELEGATE_SEND_BEACON = "adobe-analytics::actions::send-beacon"
DELEGATE_CLEAR_VARIABLES = "adobe-analytics::actions::clear-variables"
DELEGATE_APPEND_TO_LIST = "common-analytics-plugins::actions::initialize-apl"
DELEGATE_CORE_CLICK = "core::events::click"
DELEGATE_CORE_HOVER = "core::events::hover"
DELEGATE_CORE_ENTERS_VIEWPORT = "core::events::enters-viewport"
DELEGATE_CORE_CUSTOM_CODE_EVENT = "core::events::custom-code"
DELEGATE_CUSTOM_CODE_ACTION = "core::actions::custom-code"

# Multiple Launch rules commonly share these ACDL event keys. Listen rules for
# them must carry a Heal scope condition or every matching site push fires all
# of them (false-positive CTA health after a phone/whatsapp-only heal).
_SHARED_DATALAYER_EVENT_KEYS = frozenset(
    {
        "clickinteraction",
        "internalcampaignclick",
        "ctaclick",
    }
)

EXTENSION_CLIENT_DATA_LAYER = "client-data-layer"
EXTENSION_ADOBE_ANALYTICS = "adobe-analytics"
EXTENSION_COMMON_PLUGINS = "common-analytics-plugins"
EXTENSION_CORE = "core"

DATA_ELEMENT_TOKEN_RE = re.compile(r"%([^%]+)%")

DEFAULT_GLOBAL_PAGE_EVENT_NAME = "pageLoad"

# Core extension DE used when no Name/PageName data element is available.
# Always resolves at runtime (document.title), so page-view proof can see pageName.
GLOBAL_PAGE_INFO_TITLE_DE_NAME = "Page Info - Title"
CORE_PAGE_INFO_DELEGATE = "core::dataElements::page-info"


def data_element_map_key(kpi_name: str, evar_name: str) -> str:
    """Composite lookup key when multiple KPIs reuse eVar1/eVar2."""
    kpi = str(kpi_name or "").strip()
    evar = str(evar_name or "").strip()
    if kpi and evar:
        return f"{kpi}|{evar}"
    return evar


def lookup_data_element_name(
    evar_info: Dict[str, Any],
    rule: Dict[str, Any],
    data_elements_map: Dict[str, str],
) -> str:
    evar_name_key = str(evar_info.get("name") or "").strip()
    if not evar_name_key:
        return ""
    kpi_name = str(evar_info.get("kpi_name") or rule.get("kpi_name") or "").strip()
    composite_key = data_element_map_key(kpi_name, evar_name_key)
    return (
        data_elements_map.get(composite_key)
        or data_elements_map.get(evar_name_key)
        or ""
    )


def heal_uses_click_trigger(rule: Dict[str, Any]) -> bool:
    """True when inject mode uses Core Click + CSS selector (CTA / link heals)."""
    if str(rule.get("trigger_mode") or "").strip().lower() != "inject":
        return False
    if (
        heal_uses_scroll_inject_trigger(rule)
        or heal_uses_hover_inject_trigger(rule)
        or heal_uses_impression_inject_trigger(rule)
        or heal_uses_gesture_inject_trigger(rule)
    ):
        return False
    return True


def heal_uses_scroll_inject_trigger(rule: Dict[str, Any]) -> bool:
    """True when inject mode uses Core custom-code scroll milestones (no CSS selector)."""
    if str(rule.get("trigger_mode") or "").strip().lower() != "inject":
        return False
    from core.heal.launch.core.trigger_mode import is_scroll_interaction

    return is_scroll_interaction(
        str(rule.get("interaction_filter_key") or ""),
        trigger_type=str(rule.get("trigger_type") or ""),
    )


def heal_uses_hover_inject_trigger(rule: Dict[str, Any]) -> bool:
    """True when inject mode uses Core Hover (mouseover) + CSS selector."""
    if str(rule.get("trigger_mode") or "").strip().lower() != "inject":
        return False
    from core.heal.launch.core.launch_rule_scope import is_hover_interaction

    return is_hover_interaction(
        str(rule.get("interaction_filter_key") or ""),
        str(rule.get("trigger_type") or ""),
    )


def heal_uses_impression_inject_trigger(rule: Dict[str, Any]) -> bool:
    """True when inject mode uses Core enters-viewport (toast / status feedback)."""
    if str(rule.get("trigger_mode") or "").strip().lower() != "inject":
        return False
    from core.heal.launch.core.launch_rule_scope import is_feedback_impression_interaction

    return is_feedback_impression_interaction(
        str(rule.get("interaction_filter_key") or ""),
        str(rule.get("trigger_type") or ""),
    )


def heal_uses_gesture_inject_trigger(rule: Dict[str, Any]) -> bool:
    """True when inject mode uses Core custom-code swipe/drag/pinch (not click)."""
    if str(rule.get("trigger_mode") or "").strip().lower() != "inject":
        return False
    from core.heal.launch.core.launch_rule_scope import is_gesture_interaction

    return is_gesture_interaction(
        str(rule.get("interaction_filter_key") or ""),
        str(rule.get("trigger_type") or ""),
    )


def validate_trigger_mode_intent(rule: Dict[str, Any]) -> Optional[str]:
    """Reject missing or contradictory Auto-Heal trigger strategies."""
    name = str(rule.get("name") or LABEL_UNNAMED_RULE)
    mode = str(rule.get("trigger_mode") or "").strip().lower()
    selector = str(rule.get("element_selector") or "").strip()
    push_source = str(rule.get("heal_datalayer_push_source") or "").strip()

    if not mode:
        if selector or push_source:
            return (
                f"Rule '{name}' is missing trigger_mode; Auto Heal must explicitly "
                "choose listen, inject, or blocked."
            )
        # Non-heal rules created before Phase 2 retain their legacy listen chain.
        return None
    if mode not in {"listen", "inject", "blocked"}:
        return f"Rule '{name}' has unsupported trigger_mode '{mode}'."
    if mode == "blocked":
        reason = str(rule.get("trigger_mode_reason") or "requirements are insufficient")
        return f"Rule '{name}' trigger mode is blocked: {reason}."
    if mode == "listen" and push_source:
        return (
            f"Rule '{name}' listen mode must not contain injected data-layer push code."
        )
    if mode == "listen":
        event_key = str(
            rule.get("event_datalayer_name") or rule.get("event_key") or ""
        ).strip()
        condition = str(rule.get("condition_source") or "").strip()
        # Shared ACDL events must be subtype-gated; an unscoped listener fires
        # on every site push and false-passes unrelated CTA audits.
        if (
            event_key
            and event_key.lower() in _SHARED_DATALAYER_EVENT_KEYS
            and not condition
            and not _synthesize_listen_condition_source(rule)
        ):
            return (
                f"Rule '{name}' listen mode for event '{event_key}' requires "
                "a Heal scope condition (condition_source) so it does not fire "
                "on every matching data-layer push."
            )
    if mode == "inject":
        if is_pageload_trigger(rule.get("trigger_type")):
            return f"Rule '{name}' cannot use inject mode for a page-load trigger."
        scroll_inject = heal_uses_scroll_inject_trigger(rule)
        if not scroll_inject and not selector:
            return f"Rule '{name}' inject mode requires element_selector."
        if not push_source:
            return f"Rule '{name}' inject mode requires approved push source."
    return None


def _synthesize_listen_condition_source(rule: Dict[str, Any]) -> str:
    """Build a last-resort subtype/family condition when stamp metadata was lost."""
    filter_key = str(rule.get("interaction_filter_key") or "").strip().lower()
    if not filter_key:
        return ""
    try:
        from core.contract.generator import TrackingContract
        from core.heal.launch.core.launch_rule_scope import (
            build_datalayer_push_condition_source,
        )
    except ImportError:
        return ""
    href = ""
    if filter_key == "click_phone":
        href = "tel:"
    elif filter_key == "click_whatsapp":
        href = "https://wa.me/"
    contract = TrackingContract(
        interaction_filter_key=filter_key,
        platform="adobe_launch",
        expected_datalayer_push={},
        datalayer_event_name=str(
            rule.get("event_datalayer_name") or rule.get("event_key") or ""
        ).strip(),
        datalayer_root="",
        event_trigger_type=str(rule.get("trigger_type") or "Click").strip() or "Click",
    )
    return str(
        build_datalayer_push_condition_source(contract, {"href": href}) or ""
    ).strip()


_DATALAYER_PUSH_SOURCE_RE = re.compile(
    inject_push_source_pattern(), re.IGNORECASE
)


def classify_rule_components_trigger_mode(
    components: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    P2-REQ-007 — classify an existing Reactor rule's event strategy (read-only).

    - Client Data Layer event only            → legacy ``listen``
    - Core Click event + push-code action     → legacy ``inject``
    - both event kinds, or unrecognized chain → ``blocked``
    """
    has_listen_event = False
    has_click_event = False
    has_hover_event = False
    has_scroll_event = False
    has_impression_event = False
    has_gesture_event = False
    has_push_action = False
    event_key = ""
    element_selector = ""

    for component in components or []:
        if not isinstance(component, dict):
            continue
        delegate_id = _component_delegate_id(component)
        settings = _component_settings(component)
        if delegate_id == DELEGATE_DATALAYER_PUSH:
            has_listen_event = True
            event_key = str(settings.get("eventKey") or "").strip() or event_key
        elif delegate_id == DELEGATE_CORE_CLICK:
            has_click_event = True
            element_selector = (
                str(settings.get("elementSelector") or "").strip() or element_selector
            )
        elif delegate_id == DELEGATE_CORE_HOVER:
            has_hover_event = True
            element_selector = (
                str(settings.get("elementSelector") or "").strip() or element_selector
            )
        elif delegate_id == DELEGATE_CORE_ENTERS_VIEWPORT:
            has_impression_event = True
            element_selector = (
                str(settings.get("elementSelector") or "").strip() or element_selector
            )
        elif delegate_id == DELEGATE_CORE_CUSTOM_CODE_EVENT:
            source = str(settings.get("source") or "")
            if "milestones" in source or "scrollPercent" in source:
                has_scroll_event = True
            elif (
                "touchstart" in source
                or "pointerdown" in source
                or "dragstart" in source
            ):
                has_gesture_event = True
        elif delegate_id == DELEGATE_CUSTOM_CODE_ACTION:
            source = str(settings.get("source") or "")
            if _DATALAYER_PUSH_SOURCE_RE.search(source):
                has_push_action = True

    if has_listen_event and (
        has_click_event
        or has_hover_event
        or has_scroll_event
        or has_impression_event
        or has_gesture_event
        or has_push_action
    ):
        mode, reason = "blocked", "mixed_event_sources"
    elif has_listen_event:
        mode, reason = "listen", "legacy_client_data_layer_event"
    elif has_click_event and has_push_action:
        mode, reason = "inject", "legacy_core_click_push"
    elif has_hover_event and has_push_action:
        mode, reason = "inject", "legacy_core_hover_push"
    elif has_impression_event and has_push_action:
        mode, reason = "inject", "legacy_core_enters_viewport_push"
    elif has_scroll_event and has_push_action:
        mode, reason = "inject", "legacy_core_scroll_push"
    elif has_gesture_event and has_push_action:
        mode, reason = "inject", "legacy_core_gesture_push"
    else:
        mode, reason = "blocked", "unrecognized_component_chain"

    return {
        "trigger_mode": mode,
        "trigger_mode_reason": reason,
        "legacy": True,
        "event_key": event_key,
        "element_selector": element_selector,
    }


__all__ = [
    "DELEGATE_DATALAYER_PUSH",
    "DELEGATE_SEND_BEACON",
    "DELEGATE_SET_VARIABLES",
    "EXTENSION_ADOBE_ANALYTICS",
    "DEFAULT_GLOBAL_PAGE_EVENT_NAME",
    "GLOBAL_PAGE_INFO_TITLE_DE_NAME",
    "CORE_PAGE_INFO_DELEGATE",
    "build_global_page_send_beacon_settings",
    "build_global_page_set_variables_settings",
    "merge_pageload_metrics_into_global_tracker",
    "collect_pageload_rules",
    "global_page_tracker_covers_desired",
    "classify_rule_components_trigger_mode",
    "build_rule_component_payloads",
    "resolve_global_page_event_name",
    "resolve_global_page_name_token",
    "build_send_beacon_settings",
    "normalize_launch_send_beacon_link_type",
    "build_set_variables_tracker_properties",
    "tracker_properties_have_analytics_content",
    "components_for_deploy_manifest",
    "components_from_rule_payloads",
    "components_include_page_name_set_variables",
    "build_desired_rule_component_manifest",
    "extract_condition_source_from_components",
    "extract_element_selector_from_components",
    "rule_component_manifests_match",
    "inspect_rule_send_beacon_structure",
    "interaction_rule_requires_send_beacon",
    "canonicalize_trigger_type",
    "is_pageload_trigger",
    "resolve_global_page_beacon_exists",
    "rule_requires_send_beacon",
    "set_variables_settings_have_page_name",
    "summarize_heal_send_beacon_plan",
    "validate_analytics_mapping_completeness",
    "validate_data_element_dependencies",
    "validate_rule_components_have_send_beacon",
    "validate_rule_components_from_payloads",
    "validate_rules_send_beacon_readiness",
    "validate_trigger_mode_intent",
    "heal_uses_click_trigger",
    "heal_uses_gesture_inject_trigger",
    "heal_uses_hover_inject_trigger",
    "heal_uses_impression_inject_trigger",
    "heal_uses_scroll_inject_trigger",
    "DELEGATE_CORE_CLICK",
    "DELEGATE_CORE_HOVER",
]


def resolve_global_page_beacon_exists(
    *,
    skip_global_rule_creation: bool,
) -> bool:
    """
    True when a page-view beacon will fire from the global rule.

    - skip_global_rule_creation=True  → property already has a verified page Send Beacon
    - skip_global_rule_creation=False → this deploy batch creates/repairs the global
      page-view rule with Send Beacon (type=page)

    Pageload metric rules must not Send Beacon when True (append-to-list only).
    Callers must fail the deploy if global create/repair fails when skip is False.
    """
    # Both paths guarantee a page beacon; metric rules stay append-only.
    _ = skip_global_rule_creation
    return True


def rule_requires_send_beacon(
    rule: Dict[str, Any],
    *,
    global_page_beacon_exists: bool = True,
) -> bool:
    """
    Return True when the rule chain must include Send Beacon.

    Interaction rules always send their own beacon. Pageload metric rules send a
    beacon only when no global page-view rule will fire (append-to-list otherwise).
    """
    if not is_pageload_trigger(rule.get("trigger_type")):
        return True
    return not global_page_beacon_exists


def interaction_rule_requires_send_beacon(rule: Dict[str, Any]) -> bool:
    """Non-pageload interaction rules must include a Send Beacon action."""
    return rule_requires_send_beacon(rule, global_page_beacon_exists=True)


def resolve_global_page_event_name(rules: List[Dict[str, Any]]) -> str:
    """
    Return the Client Data Layer eventKey for the global page-view rule.

    Uses the first pageload metric's datalayer_event_name from Define Goals so the
    global Send Beacon rule listens for the same event the website pushes.
    """
    for rule in rules or []:
        if not isinstance(rule, dict):
            continue
        if not is_pageload_trigger(rule.get("trigger_type")):
            continue
        event_name = str(
            rule.get("event_datalayer_name") or rule.get("event_key") or ""
        ).strip()
        if event_name:
            return event_name
    return DEFAULT_GLOBAL_PAGE_EVENT_NAME


def _is_page_name_data_element_name(name: str) -> bool:
    """True for PageName / |Name / Page Info - Title DEs (not FormName, ButtonName, …)."""
    text = str(name or "").strip()
    if not text:
        return False
    lower = text.lower()
    if lower in {"page info - title", LABEL_PAGE_NAME, "pagename"}:
        return True
    if LABEL_PAGE_NAME in lower or lower.endswith("|pagename"):
        return True
    # Exact trailing segment "|Name" — avoids FormName / ButtonName false positives.
    return lower.endswith("|name")


def _find_page_name_de_in_map(data_elements_map: Dict[str, str]) -> Optional[str]:
    """Pick the best page-name data element already present in the heal DE map."""
    candidates: List[str] = []
    for value in (data_elements_map or {}).values():
        name = str(value or "").strip()
        if name and _is_page_name_data_element_name(name):
            candidates.append(name)
    if not candidates:
        return None

    def _rank(name: str) -> Tuple[int, str]:
        lower = name.lower()
        if "pagename" in lower or LABEL_PAGE_NAME in lower:
            return (0, lower)
        if lower.endswith("|name"):
            return (1, lower)
        if "title" in lower:
            return (2, lower)
        return (3, lower)

    return sorted(set(candidates), key=_rank)[0]


def _pageload_page_name_data_element_token(
    rule: Dict[str, Any],
    data_elements_map: Dict[str, str],
) -> Optional[str]:
    """Resolve %DataElement% token for pageName on pageload Set Variables actions."""
    associated_evars = rule.get("associated_evars") or []
    preferred: List[Dict[str, Any]] = []
    fallback: List[Dict[str, Any]] = []
    for evar_info in associated_evars:
        if not isinstance(evar_info, dict):
            continue
        dim = str(evar_info.get("dimension_name") or "").strip().lower()
        if dim in {LABEL_PAGE_NAME, "pagename"} or LABEL_PAGE_NAME in dim:
            preferred.append(evar_info)
        else:
            fallback.append(evar_info)

    for bucket in (preferred, fallback):
        for evar_info in bucket:
            data_element_name = lookup_data_element_name(evar_info, rule, data_elements_map)
            if data_element_name:
                return f"%{data_element_name}%"

    # Tag-presence / adobe_page_view heals often have Name DEs in the map but no
    # associated_evars on the pageload rule — still wire pageName from the map.
    mapped_name = _find_page_name_de_in_map(data_elements_map)
    if mapped_name:
        return f"%{mapped_name}%"
    return None


def resolve_global_page_name_token(
    data_elements_map: Optional[Dict[str, str]] = None,
) -> str:
    """
    Token for the global Page View rule's pageName.

    Always uses Core Page Info - Title (ensured at deploy) so the page-view
    beacon carries a non-empty pageName for audit/proof. Name/PageName DEs from
    the heal map still map to eVars on metric rules; they are not required here.
    """
    del data_elements_map  # reserved for future Name-DE preference without empty-wire risk
    return f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%"


def collect_pageload_rules(rules: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Return rule intents whose trigger is pageload (candidate for global beacon merge)."""
    out: List[Dict[str, Any]] = []
    for rule in rules or []:
        if isinstance(rule, dict) and is_pageload_trigger(rule.get("trigger_type")):
            out.append(rule)
    return out


def _merge_tracker_variable_lists(
    target: Dict[str, Dict[str, Any]],
    entries: Any,
) -> None:
    if not isinstance(entries, list):
        return
    for item in entries:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        target[name] = item


def merge_pageload_metrics_into_global_tracker(
    rules: Optional[List[Dict[str, Any]]],
    data_elements_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Phase 3 — union pageload metric Set Variables onto the global page tracker.

    Pageload metric rules only append-to-list when a global page Send Beacon exists.
    Their eVars/props/events must ride the global page hit or they never appear on
    ``/b/ss/``. Global pageName always stays Core Page Info - Title.
    """
    de_map = data_elements_map if isinstance(data_elements_map, dict) else {}
    merged: Dict[str, Any] = {
        "pageName": resolve_global_page_name_token(de_map),
    }
    evars_by_name: Dict[str, Dict[str, Any]] = {}
    props_by_name: Dict[str, Dict[str, Any]] = {}
    events_by_name: Dict[str, Dict[str, Any]] = {}

    for rule in collect_pageload_rules(rules):
        tracker = build_set_variables_tracker_properties(rule, de_map)
        _merge_tracker_variable_lists(evars_by_name, tracker.get("eVars"))
        _merge_tracker_variable_lists(props_by_name, tracker.get("props"))
        _merge_tracker_variable_lists(events_by_name, tracker.get("events"))

    if evars_by_name:
        merged["eVars"] = list(evars_by_name.values())
    if props_by_name:
        merged["props"] = list(props_by_name.values())
    if events_by_name:
        merged["events"] = list(events_by_name.values())
    return merged


def build_global_page_set_variables_settings(
    data_elements_map: Optional[Dict[str, str]] = None,
    *,
    pageload_rules: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Set Variables settings for the global page-view rule (pageName + merged metrics)."""
    return {
        "trackerProperties": merge_pageload_metrics_into_global_tracker(
            pageload_rules,
            data_elements_map,
        )
    }


def _parse_set_variables_tracker(settings: Any) -> Dict[str, Any]:
    parsed = settings
    if isinstance(settings, str):
        try:
            parsed = json.loads(settings)
        except Exception:
            return {}
    if not isinstance(parsed, dict):
        return {}
    tracker = parsed.get("trackerProperties")
    return tracker if isinstance(tracker, dict) else {}


def _tracker_entry_names(entries: Any) -> Set[str]:
    names: Set[str] = set()
    if not isinstance(entries, list):
        return names
    for item in entries:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            if name:
                names.add(name)
    return names


def global_page_tracker_covers_desired(
    existing_settings: Any,
    desired_settings: Dict[str, Any],
) -> bool:
    """True when existing global Set Variables already carries desired pageName + metrics."""
    existing = _parse_set_variables_tracker(existing_settings)
    desired_tracker = (
        desired_settings.get("trackerProperties")
        if isinstance(desired_settings, dict)
        else {}
    )
    if not isinstance(desired_tracker, dict):
        desired_tracker = {}
    if not str(existing.get("pageName") or "").strip():
        return False
    for key in ("eVars", "props", "events"):
        desired_names = _tracker_entry_names(desired_tracker.get(key))
        if not desired_names:
            continue
        existing_names = _tracker_entry_names(existing.get(key))
        if not desired_names.issubset(existing_names):
            return False
    return True


def set_variables_settings_have_page_name(settings: Any) -> bool:
    """True when Set Variables settings already carry a non-empty pageName."""
    tracker = _parse_set_variables_tracker(settings)
    return bool(str(tracker.get("pageName") or "").strip())


def components_include_page_name_set_variables(
    components: List[Dict[str, Any]],
) -> bool:
    """True when rule components include Set Variables with pageName populated."""
    for component in components or []:
        if not isinstance(component, dict):
            continue
        attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
        if attrs.get("delegate_descriptor_id") != DELEGATE_SET_VARIABLES:
            continue
        if set_variables_settings_have_page_name(attrs.get("settings")):
            return True
    return False


def build_event_display_name(rule: Dict[str, Any]) -> Optional[str]:
    """Build the Set Variables events entry from Define Goals event fields."""
    event_name = rule.get("event_name")
    if not event_name:
        return None
    metric_name = rule.get("metric_name") or event_name
    event_id = rule.get("event_id")
    if event_id:
        return f"{event_name}: {metric_name}"
    return str(metric_name)


def _tracker_variable_entries(
    associated: Any,
    rule: Dict[str, Any],
    data_elements_map: Dict[str, str],
) -> List[Dict[str, str]]:
    """Map associated eVar/prop intents to Set Variables name/value entries."""
    entries: List[Dict[str, str]] = []
    if not isinstance(associated, list):
        return entries
    for var_info in associated:
        if not isinstance(var_info, dict):
            continue
        var_name_key = str(var_info.get("name") or "").strip()
        if not var_name_key:
            continue
        data_element_full_name = lookup_data_element_name(
            var_info,
            rule,
            data_elements_map,
        )
        if not data_element_full_name:
            continue
        entries.append(
            {
                "name": var_name_key,
                "type": "value",
                "value": f"%{data_element_full_name}%",
            }
        )
    return entries


def build_set_variables_tracker_properties(
    rule: Dict[str, Any],
    data_elements_map: Dict[str, str],
) -> Dict[str, Any]:
    """
    Build trackerProperties for the Set Variables action.

    eVars/props are included only when a matching data element exists in
    data_elements_map. No substitute tokens are invented for missing data elements.
    Pageload page beacons always receive pageName (Name DE or Page Info - Title).
    """
    tracker_properties: Dict[str, Any] = {}

    evars_list = _tracker_variable_entries(
        rule.get("associated_evars"),
        rule,
        data_elements_map,
    )
    if evars_list:
        tracker_properties["eVars"] = evars_list

    props_list = _tracker_variable_entries(
        rule.get("associated_props"),
        rule,
        data_elements_map,
    )
    if props_list:
        tracker_properties["props"] = props_list

    event_display_name = build_event_display_name(rule)
    if event_display_name:
        tracker_properties["events"] = [{"name": event_display_name}]

    if is_pageload_trigger(rule.get("trigger_type")):
        page_name_token = _pageload_page_name_data_element_token(rule, data_elements_map)
        if not page_name_token:
            # Page Send Beacon must carry pageName; Core Page Info - Title always resolves.
            page_name_token = f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%"
        tracker_properties["pageName"] = page_name_token

    return tracker_properties


def tracker_properties_have_analytics_content(tracker: Dict[str, Any]) -> bool:
    """True when Set Variables would serialize at least one AA query parameter."""
    if not isinstance(tracker, dict):
        return False
    if tracker.get("pageName"):
        return True
    if tracker.get("events"):
        return True
    if tracker.get("eVars"):
        return True
    if tracker.get("props"):
        return True
    return False


def normalize_launch_send_beacon_link_type(link_type: Any) -> str:
    """Map pe=lnk_* wire values to Adobe Launch Send Beacon linkType (o|d|e)."""
    text = str(link_type or "").strip().lower()
    if text.startswith("lnk_") and len(text) >= 5:
        text = text[4]
    if text in {"o", "d", "e"}:
        return text
    return "o"


def build_send_beacon_settings(rule: Dict[str, Any]) -> Dict[str, Any]:
    """Build Send Beacon action settings from rule intent (beacon_type + link_settings)."""
    raw_beacon = str(rule.get("beacon_type") or "").strip().lower()
    if not raw_beacon:
        raise ValueError(
            f"Rule '{rule.get('name')}' is missing beacon_type required for Send Beacon."
        )
    # Launch Send Beacon schema only accepts type page|link (not pe=lnk_* wire values).
    if raw_beacon == PAGE_BEACON_TYPE:
        beacon_type = PAGE_BEACON_TYPE
    elif raw_beacon in {LINK_BEACON_TYPE, "lnk_o", "lnk_d", "lnk_e", "o", "d", "e", "tl"}:
        beacon_type = LINK_BEACON_TYPE
    else:
        beacon_type = (
            PAGE_BEACON_TYPE if is_pageload_trigger(rule.get("trigger_type")) else LINK_BEACON_TYPE
        )
    settings: Dict[str, Any] = {"type": beacon_type}
    link_settings = rule.get("link_settings")
    if isinstance(link_settings, dict) and beacon_type == LINK_BEACON_TYPE:
        link_name = str(link_settings.get("linkName") or rule.get("metric_name") or "").strip()
        link_type = normalize_launch_send_beacon_link_type(link_settings.get("linkType"))
        if link_name:
            settings["linkName"] = link_name
        settings["linkType"] = link_type
    return settings


def build_global_page_send_beacon_settings() -> Dict[str, str]:
    """Settings for the global page-view Send Beacon action."""
    return {"type": PAGE_BEACON_TYPE}


def _rule_component_relationships(
    extension_id: str,
    rule_id: str,
) -> Dict[str, Any]:
    return {
        "extension": {"data": {"id": extension_id, "type": "extensions"}},
        "rules": {"data": [{"id": rule_id, "type": "rules"}]},
    }


def build_rule_component_payloads(
    rule: Dict[str, Any],
    rule_id: str,
    extension_ids: Dict[str, str],
    data_elements_map: Dict[str, str],
    *,
    client_data_layer_key: str = EXTENSION_CLIENT_DATA_LAYER,
    global_page_beacon_exists: bool = True,
) -> List[Dict[str, Any]]:
    """
    Return ordered Reactor rule_component POST payloads for a scoped rule.

    Rules that require Send Beacon (interaction, or pageload when no global page hit):
      Event → Set Variables (0) → Send Beacon (1) → Clear Variables (2)

    Pageload metric rule when global page beacon exists:
      Event → Set Variables (0) → append-to-list (1)
    """
    trigger_mode_error = validate_trigger_mode_intent(rule)
    if trigger_mode_error:
        raise ValueError(trigger_mode_error)

    client_data_id = extension_ids.get(client_data_layer_key)
    analytics_id = extension_ids.get(EXTENSION_ADOBE_ANALYTICS)
    plugins_id = extension_ids.get(EXTENSION_COMMON_PLUGINS)

    if not client_data_id:
        raise ValueError(
            f"Cannot build rule components for '{rule.get('name')}': "
            f"missing '{client_data_layer_key}' extension."
        )
    if not analytics_id:
        raise ValueError(
            f"Cannot build rule components for '{rule.get('name')}': "
            f"missing '{EXTENSION_ADOBE_ANALYTICS}' extension."
        )

    metric_name = str(rule.get("metric_name") or rule.get("name") or "Rule Event")
    event_key = rule.get("event_datalayer_name")
    if event_key is None:
        event_key = ""

    core_id = extension_ids.get(EXTENSION_CORE)
    use_click_trigger = heal_uses_click_trigger(rule)
    use_hover_trigger = heal_uses_hover_inject_trigger(rule)
    use_impression_trigger = heal_uses_impression_inject_trigger(rule)
    use_gesture_trigger = heal_uses_gesture_inject_trigger(rule)
    use_scroll_inject = heal_uses_scroll_inject_trigger(rule)
    payloads: List[Dict[str, Any]] = []

    if use_scroll_inject:
        if not core_id:
            raise ValueError(
                f"Cannot build scroll-inject heal rule for '{rule.get('name')}': "
                f"missing '{EXTENSION_CORE}' extension."
            )
        from core.platform.aep_websdk.rules import (
            horizontal_scroll_depth_event_source,
            scroll_depth_event_source,
        )

        filter_key = str(rule.get("interaction_filter_key") or "").strip().lower()
        event_source = (
            horizontal_scroll_depth_event_source()
            if filter_key == "horizontal_scroll"
            else scroll_depth_event_source()
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CORE_CUSTOM_CODE_EVENT,
                "name": f"Scroll depth — {metric_name}",
                "order": None,
                "settings": {"source": event_source},
                "extension_id": core_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CUSTOM_CODE_ACTION,
                "name": "Push data layer",
                "order": 0,
                "settings": {
                    "language": "javascript",
                    "source": str(rule.get("heal_datalayer_push_source") or "").strip(),
                },
                "extension_id": core_id,
            }
        )
        set_variables_order = 1
        send_beacon_order = 2
        clear_variables_order = 3
    elif use_gesture_trigger:
        if not core_id:
            raise ValueError(
                f"Cannot build gesture-inject heal rule for '{rule.get('name')}': "
                f"missing '{EXTENSION_CORE}' extension."
            )
        from core.platform.aep_websdk.rules import GESTURE_EVENT_SOURCE_BY_FILTER_KEY

        filter_key = str(rule.get("interaction_filter_key") or "").strip().lower() or "swipe"
        factory = GESTURE_EVENT_SOURCE_BY_FILTER_KEY.get(filter_key)
        if factory is None:
            factory = GESTURE_EVENT_SOURCE_BY_FILTER_KEY["swipe"]
        selector = str(rule.get("element_selector") or "").strip()
        if filter_key == "swipe":
            event_source = (
                factory(selector, debounce_key="launch")
                if selector
                else factory(debounce_key="launch")
            )
        else:
            event_source = factory(selector) if selector else factory()
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CORE_CUSTOM_CODE_EVENT,
                "name": f"Gesture — {metric_name}",
                "order": None,
                "settings": {"source": event_source},
                "extension_id": core_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CUSTOM_CODE_ACTION,
                "name": "Push data layer",
                "order": 0,
                "settings": {
                    "language": "javascript",
                    "source": str(rule.get("heal_datalayer_push_source") or "").strip(),
                },
                "extension_id": core_id,
            }
        )
        set_variables_order = 1
        send_beacon_order = 2
        clear_variables_order = 3
    elif use_hover_trigger:
        if not core_id:
            raise ValueError(
                f"Cannot build hover-trigger heal rule for '{rule.get('name')}': "
                f"missing '{EXTENSION_CORE}' extension."
            )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CORE_HOVER,
                "name": f"Hover — {metric_name}",
                "order": None,
                "settings": {
                    "elementSelector": str(rule.get("element_selector") or "").strip(),
                    # Core hover schema requires delay >= 1 (delay:0 never fires).
                    "delay": 100,
                },
                "extension_id": core_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CUSTOM_CODE_ACTION,
                "name": "Push data layer",
                "order": 0,
                "settings": {
                    "language": "javascript",
                    "source": str(rule.get("heal_datalayer_push_source") or "").strip(),
                },
                "extension_id": core_id,
            }
        )
        set_variables_order = 1
        send_beacon_order = 2
        clear_variables_order = 3
    elif use_impression_trigger:
        if not core_id:
            raise ValueError(
                f"Cannot build impression-trigger heal rule for '{rule.get('name')}': "
                f"missing '{EXTENSION_CORE}' extension."
            )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CORE_ENTERS_VIEWPORT,
                "name": f"Enters viewport — {metric_name}",
                "order": None,
                "settings": {
                    "elementSelector": str(rule.get("element_selector") or "").strip(),
                    # firstEntry: one fire per matching element per page view (dynamic
                    # toasts / banners are still picked up by Core's element poller).
                    "frequency": "firstEntry",
                },
                "extension_id": core_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CUSTOM_CODE_ACTION,
                "name": "Push data layer",
                "order": 0,
                "settings": {
                    "language": "javascript",
                    "source": str(rule.get("heal_datalayer_push_source") or "").strip(),
                },
                "extension_id": core_id,
            }
        )
        set_variables_order = 1
        send_beacon_order = 2
        clear_variables_order = 3
    elif use_click_trigger:
        if not core_id:
            raise ValueError(
                f"Cannot build click-trigger heal rule for '{rule.get('name')}': "
                f"missing '{EXTENSION_CORE}' extension."
            )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CORE_CLICK,
                "name": f"Click — {metric_name}",
                "order": None,
                "settings": {
                    "elementSelector": str(rule.get("element_selector") or "").strip(),
                    "bubbleFireIfParent": True,
                    "bubbleFireIfChildFired": True,
                },
                "extension_id": core_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CUSTOM_CODE_ACTION,
                "name": "Push data layer",
                "order": 0,
                "settings": {
                    "language": "javascript",
                    "source": str(rule.get("heal_datalayer_push_source") or "").strip(),
                },
                "extension_id": core_id,
            }
        )
        set_variables_order = 1
        send_beacon_order = 2
        clear_variables_order = 3
    else:
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_DATALAYER_PUSH,
                "name": metric_name,
                "order": None,
                "settings": {
                    "scope": "all",
                    "method": "specificEvent",
                    "eventKey": event_key,
                },
                "extension_id": client_data_id,
            },
        )
        set_variables_order = 0
        send_beacon_order = 1
        clear_variables_order = 2

    condition_source = str(rule.get("condition_source") or "").strip()
    if (
        not condition_source
        and not use_click_trigger
        and not use_scroll_inject
        and not use_impression_trigger
        and not use_hover_trigger
        and not use_gesture_trigger
    ):
        # Recover family/subtype gates when observed merges dropped stamp metadata.
        condition_source = _synthesize_listen_condition_source(rule)
        if condition_source:
            rule = {**rule, "condition_source": condition_source}
    if (
        condition_source
        and core_id
        and not use_click_trigger
        and not use_scroll_inject
        and not use_impression_trigger
        and not use_hover_trigger
        and not use_gesture_trigger
    ):
        payloads.append(
            {
                "delegate_descriptor_id": CORE_CONDITIONS_CUSTOM_CODE,
                "name": "Heal scope condition",
                "order": 0,
                "settings": {"source": condition_source},
                "extension_id": core_id,
            }
        )

    payloads.append(
        {
            "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
            "name": "Set Variables",
            "order": set_variables_order,
            "settings": {
                "trackerProperties": build_set_variables_tracker_properties(
                    rule,
                    data_elements_map,
                )
            },
            "extension_id": analytics_id,
        }
    )

    if rule_requires_send_beacon(
        rule,
        global_page_beacon_exists=global_page_beacon_exists,
    ):
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_SEND_BEACON,
                "name": "send-beacon",
                "order": send_beacon_order,
                "settings": build_send_beacon_settings(rule),
                "extension_id": analytics_id,
            }
        )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_CLEAR_VARIABLES,
                "name": "clear-variables",
                "order": clear_variables_order,
                "settings": {},
                "extension_id": analytics_id,
            }
        )
    else:
        if not plugins_id:
            raise ValueError(
                f"Cannot build pageload rule components for '{rule.get('name')}': "
                f"missing '{EXTENSION_COMMON_PLUGINS}' extension."
            )
        payloads.append(
            {
                "delegate_descriptor_id": DELEGATE_APPEND_TO_LIST,
                "name": "append-to-list",
                "order": 1,
                "settings": {
                    "target": f"{NAMESPACE_DIGITAL_DATA}.page.pageInfo.pageName",
                    "separator": "|",
                    "overwrite": False,
                },
                "extension_id": plugins_id,
            }
        )

    reactor_payloads: List[Dict[str, Any]] = []
    for spec in payloads:
        attrs: Dict[str, Any] = {
            "delegate_descriptor_id": spec["delegate_descriptor_id"],
            "name": spec["name"],
            "settings": json.dumps(spec["settings"]),
        }
        if spec["order"] is not None:
            attrs["order"] = spec["order"]
        reactor_payloads.append(
            {
                "data": {
                    "attributes": attrs,
                    "relationships": _rule_component_relationships(
                        spec["extension_id"],
                        rule_id,
                    ),
                    "type": "rule_components",
                }
            }
        )
    return reactor_payloads


def _variable_has_data_layer_path(var_info: Dict[str, Any]) -> bool:
    path = (
        var_info.get("data_layer_path")
        or var_info.get("datalayer_path")
        or var_info.get("path")
        or var_info.get("Path")
    )
    if isinstance(path, list):
        return any(str(segment or "").strip() for segment in path)
    return bool(str(path or "").strip())


# Backward-compatible alias used by older call sites / tests.
_evar_has_data_layer_path = _variable_has_data_layer_path


def _validate_associated_variable_mappings(
    *,
    rule_name: str,
    associated: Any,
    mapped_names: Set[str],
    tracker_entries: Any,
    label: str,
) -> Optional[str]:
    """Fail when listed eVars/props lack paths or are missing from Set Variables."""
    if not isinstance(associated, list):
        return None
    for var_info in associated:
        if not isinstance(var_info, dict):
            continue
        var_name_key = str(var_info.get("name") or "").strip()
        if not var_name_key:
            continue
        if not _variable_has_data_layer_path(var_info):
            return (
                f"Rule '{rule_name}' {label} {var_name_key} is missing data_layer_path. "
                "Define Goals must include a non-empty data_layer_path before Auto Heal."
            )
        if var_name_key not in mapped_names:
            return (
                f"Rule '{rule_name}' is missing Set Variables mapping for {var_name_key}. "
                "Ensure data_layer_path and data element creation are configured."
            )
        var_entry = next(
            (
                item
                for item in (tracker_entries or [])
                if isinstance(item, dict)
                and str(item.get("name") or "").strip() == var_name_key
            ),
            None,
        )
        token_value = str((var_entry or {}).get("value") or "").strip()
        if not token_value or not DATA_ELEMENT_TOKEN_RE.fullmatch(token_value):
            return (
                f"Rule '{rule_name}' Set Variables {label} {var_name_key} "
                "must reference a data element token (%DE%)."
            )
    return None


def collect_data_element_tokens(value: Any) -> Set[str]:
    """Collect %DataElementName% tokens from nested settings JSON."""
    tokens: Set[str] = set()
    if isinstance(value, str):
        tokens.update(match.group(1) for match in DATA_ELEMENT_TOKEN_RE.finditer(value))
    elif isinstance(value, dict):
        for nested in value.values():
            tokens.update(collect_data_element_tokens(nested))
    elif isinstance(value, list):
        for nested in value:
            tokens.update(collect_data_element_tokens(nested))
    return tokens


def validate_data_element_dependencies(
    rules: List[Dict[str, Any]],
    data_elements_map: Dict[str, str],
    *,
    known_data_element_names: Optional[Set[str]] = None,
) -> Optional[str]:
    """
    Module 6 — fail when Set Variables references unresolved data element tokens.

    No silent eVar/prop omission: every associated variable with a data_layer_path
    must map to a DE. Core Page Info - Title is always treated as resolved.
    """
    resolved_names: Set[str] = set(known_data_element_names or set())
    resolved_names.add(GLOBAL_PAGE_INFO_TITLE_DE_NAME)
    resolved_names.update(
        str(name).strip() for name in data_elements_map.values() if str(name).strip()
    )

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_name = str(rule.get("name") or LABEL_UNNAMED_RULE)

        for associated, label in (
            (rule.get("associated_evars") or [], "eVar"),
            (rule.get("associated_props") or [], "prop"),
        ):
            for var_info in associated:
                if not isinstance(var_info, dict):
                    continue
                var_name_key = str(var_info.get("name") or "").strip()
                if not var_name_key or not _variable_has_data_layer_path(var_info):
                    continue
                if not lookup_data_element_name(var_info, rule, data_elements_map):
                    return (
                        f"Rule '{rule_name}' requires data element for {var_name_key}. "
                        "Create the data element or fix data_layer_path in Define Goals."
                    )

        tracker = build_set_variables_tracker_properties(rule, data_elements_map)
        for token in collect_data_element_tokens(tracker):
            if token not in resolved_names:
                return (
                    f"Rule '{rule_name}' has unresolved data element reference '%{token}%'. "
                    "Create the data element before publish."
                )

    return None


def validate_analytics_mapping_completeness(
    rules: List[Dict[str, Any]],
    data_elements_map: Dict[str, str],
    *,
    global_page_beacon_exists: bool = True,
) -> Optional[str]:
    """
    Module 8 — validate eVars, props, events, and pageName appear in Set Variables.

    Phase 3: pageload metric rules that only append-to-list still must resolve onto
    the global page Set Variables merge (they ride the shared page Send Beacon).
    """
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_name = str(rule.get("name") or LABEL_UNNAMED_RULE)
        requires_own_beacon = rule_requires_send_beacon(
            rule,
            global_page_beacon_exists=global_page_beacon_exists,
        )
        is_pageload_append_only = (
            is_pageload_trigger(rule.get("trigger_type"))
            and global_page_beacon_exists
            and not requires_own_beacon
        )
        if not requires_own_beacon and not is_pageload_append_only:
            continue

        tracker = build_set_variables_tracker_properties(rule, data_elements_map)
        if requires_own_beacon and not tracker_properties_have_analytics_content(tracker):
            return (
                f"Rule '{rule_name}' Set Variables would publish empty trackerProperties. "
                "Define Goals must include event_name and/or dimension eVars/props with "
                "data_layer_path so Adobe Analytics query parameters appear on the beacon."
            )

        events = tracker.get("events") or []
        if not is_pageload_trigger(rule.get("trigger_type")) and not rule.get("event_name"):
            return (
                f"Rule '{rule_name}' is missing event_name. "
                "Interaction Send Beacon rules require Define Goals event_name so "
                "events= appears on the Adobe Analytics request."
            )
        if rule.get("event_name"):
            if not events:
                return (
                    f"Rule '{rule_name}' is missing events mapping in Set Variables. "
                    "Define Goals must include event_id and event_name."
                )
            expected_event = build_event_display_name(rule)
            event_names = {
                str(item.get("name") or "").strip()
                for item in events
                if isinstance(item, dict)
            }
            if expected_event and expected_event not in event_names:
                return (
                    f"Rule '{rule_name}' Set Variables events entry does not match "
                    f"Define Goals event_id/event_name (expected '{expected_event}')."
                )

        if requires_own_beacon and is_pageload_trigger(rule.get("trigger_type")) and not str(
            tracker.get("pageName") or ""
        ).strip():
            return (
                f"Rule '{rule_name}' page Send Beacon is missing pageName in Set Variables. "
                "Configure a Page Name data element or ensure Core Page Info - Title exists."
            )

        mapped_evars = {
            str(item.get("name") or "").strip()
            for item in (tracker.get("eVars") or [])
            if isinstance(item, dict)
        }
        evar_error = _validate_associated_variable_mappings(
            rule_name=rule_name,
            associated=rule.get("associated_evars"),
            mapped_names=mapped_evars,
            tracker_entries=tracker.get("eVars"),
            label="eVar",
        )
        if evar_error:
            return evar_error

        mapped_props = {
            str(item.get("name") or "").strip()
            for item in (tracker.get("props") or [])
            if isinstance(item, dict)
        }
        prop_error = _validate_associated_variable_mappings(
            rule_name=rule_name,
            associated=rule.get("associated_props"),
            mapped_names=mapped_props,
            tracker_entries=tracker.get("props"),
            label="prop",
        )
        if prop_error:
            return prop_error

    # Phase 3 — confirm pageload metric mappings appear on the merged global tracker.
    if global_page_beacon_exists:
        pageload_rules = collect_pageload_rules(rules)
        if pageload_rules:
            merged = merge_pageload_metrics_into_global_tracker(
                pageload_rules,
                data_elements_map,
            )
            for rule in pageload_rules:
                rule_name = str(rule.get("name") or LABEL_UNNAMED_RULE)
                if rule_requires_send_beacon(
                    rule,
                    global_page_beacon_exists=global_page_beacon_exists,
                ):
                    continue
                mapped_evars = _tracker_entry_names(merged.get("eVars"))
                evar_error = _validate_associated_variable_mappings(
                    rule_name=f"{rule_name} (global page merge)",
                    associated=rule.get("associated_evars"),
                    mapped_names=mapped_evars,
                    tracker_entries=merged.get("eVars"),
                    label="eVar",
                )
                if evar_error:
                    return evar_error
                mapped_props = _tracker_entry_names(merged.get("props"))
                prop_error = _validate_associated_variable_mappings(
                    rule_name=f"{rule_name} (global page merge)",
                    associated=rule.get("associated_props"),
                    mapped_names=mapped_props,
                    tracker_entries=merged.get("props"),
                    label="prop",
                )
                if prop_error:
                    return prop_error
                if rule.get("event_name"):
                    expected_event = build_event_display_name(rule)
                    event_names = _tracker_entry_names(merged.get("events"))
                    if expected_event and expected_event not in event_names:
                        return (
                            f"Rule '{rule_name}' event '{expected_event}' is missing from the "
                            "global page Set Variables merge. Pageload metrics ride the shared "
                            "page Send Beacon and must contribute events there."
                        )

    return None


def validate_rules_send_beacon_readiness(
    rules: List[Dict[str, Any]],
    *,
    global_page_beacon_exists: bool = True,
) -> Optional[str]:
    """Return an error when rules requiring Send Beacon cannot produce a valid action."""
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_name = str(rule.get("name") or LABEL_UNNAMED_RULE)
        if not rule_requires_send_beacon(
            rule,
            global_page_beacon_exists=global_page_beacon_exists,
        ):
            continue
        if not str(rule.get("beacon_type") or "").strip():
            return (
                f"Rule '{rule_name}' is missing beacon_type. "
                "Check event_trigger_type in Define Goals."
            )
        datalayer_event = rule.get("event_datalayer_name")
        if datalayer_event is None or str(datalayer_event).strip() == "":
            return (
                f"Rule '{rule_name}' is missing datalayer_event_name. "
                "Define Goals events must include datalayer_event_name before Auto Heal."
            )
        if not is_pageload_trigger(rule.get("trigger_type")) and not rule.get("event_name"):
            return (
                f"Rule '{rule_name}' is missing event_name. "
                "Interaction rules require Define Goals event_name so events= is set on the beacon."
            )
        if rule.get("event_name") and not rule.get("event_id"):
            return (
                f"Rule '{rule_name}' is missing event_id. "
                "Set Variables requires event_id on Define Goals events for interaction tracking."
            )
        beacon_type = str(rule.get("beacon_type") or "").strip().lower()
        if beacon_type == LINK_BEACON_TYPE or (
            beacon_type not in {PAGE_BEACON_TYPE, LINK_BEACON_TYPE}
            and not is_pageload_trigger(rule.get("trigger_type"))
        ):
            link_settings = rule.get("link_settings") if isinstance(rule.get("link_settings"), dict) else {}
            link_name = str(
                link_settings.get("linkName") or rule.get("metric_name") or ""
            ).strip()
            if not link_name:
                return (
                    f"Rule '{rule_name}' link Send Beacon is missing linkName. "
                    "Set metric_name or link_settings.linkName so pe/pev2 appear on the beacon."
                )
    return None


def _component_delegate_id(component: Dict[str, Any]) -> str:
    attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
    return str(attrs.get("delegate_descriptor_id") or "").strip()


def _component_settings(component: Dict[str, Any]) -> Dict[str, Any]:
    attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
    raw = attrs.get("settings")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def extract_element_selector_from_components(
    components: List[Dict[str, Any]],
) -> str:
    """Return Core Click/Hover ``elementSelector`` from Reactor rule components (if any)."""
    for component in components or []:
        if not isinstance(component, dict):
            continue
        if _component_delegate_id(component) not in {
            DELEGATE_CORE_CLICK,
            DELEGATE_CORE_HOVER,
        }:
            continue
        settings = _component_settings(component)
        selector = str(settings.get("elementSelector") or "").strip()
        if selector:
            return selector
    return ""


def extract_condition_source_from_components(
    components: List[Dict[str, Any]],
) -> str:
    """Return custom-code condition ``source`` from Reactor rule components (if any)."""
    for component in components or []:
        if not isinstance(component, dict):
            continue
        if _component_delegate_id(component) != CORE_CONDITIONS_CUSTOM_CODE:
            continue
        settings = _component_settings(component)
        source = str(settings.get("source") or "").strip()
        if source:
            return source
    return ""


def validate_rule_components_from_payloads(
    component_payloads: List[Dict[str, Any]],
    rule: Dict[str, Any],
    *,
    global_page_beacon_exists: bool = True,
) -> Optional[str]:
    """Validate in-memory rule component payloads before replacing an existing rule."""
    components: List[Dict[str, Any]] = []
    for payload in component_payloads:
        attrs = (payload.get("data") or {}).get("attributes") or {}
        components.append({"attributes": attrs})
    return validate_rule_components_have_send_beacon(
        components,
        rule,
        global_page_beacon_exists=global_page_beacon_exists,
    )


def validate_rule_components_have_send_beacon(
    components: List[Dict[str, Any]],
    rule: Dict[str, Any],
    *,
    global_page_beacon_exists: bool = True,
) -> Optional[str]:
    """
    Module 7 — verify Reactor rule components include Send Beacon when required.

    Returns an error message when validation fails, else None.
    """
    rule_name = str(rule.get("name") or LABEL_UNNAMED_RULE)
    trigger_mode_error = validate_trigger_mode_intent(rule)
    if trigger_mode_error:
        return trigger_mode_error
    if not rule_requires_send_beacon(
        rule,
        global_page_beacon_exists=global_page_beacon_exists,
    ):
        return None

    delegate_ids = {_component_delegate_id(component) for component in components}
    if heal_uses_scroll_inject_trigger(rule) or heal_uses_gesture_inject_trigger(rule):
        # Scroll / gesture heals: Core custom-code event → push adobeDataLayer → Set → Beacon → Clear.
        required = {
            DELEGATE_CORE_CUSTOM_CODE_EVENT,
            DELEGATE_CUSTOM_CODE_ACTION,
            DELEGATE_SET_VARIABLES,
            DELEGATE_SEND_BEACON,
            DELEGATE_CLEAR_VARIABLES,
        }
    elif heal_uses_hover_inject_trigger(rule):
        # Hover heals: Core Hover → push adobeDataLayer → Set Variables → Beacon → Clear.
        required = {
            DELEGATE_CORE_HOVER,
            DELEGATE_CUSTOM_CODE_ACTION,
            DELEGATE_SET_VARIABLES,
            DELEGATE_SEND_BEACON,
            DELEGATE_CLEAR_VARIABLES,
        }
    elif heal_uses_impression_inject_trigger(rule):
        # Toast / status feedback: enters-viewport → push → Set → Beacon → Clear.
        required = {
            DELEGATE_CORE_ENTERS_VIEWPORT,
            DELEGATE_CUSTOM_CODE_ACTION,
            DELEGATE_SET_VARIABLES,
            DELEGATE_SEND_BEACON,
            DELEGATE_CLEAR_VARIABLES,
        }
    elif heal_uses_click_trigger(rule):
        # Click heals: Core Click → push adobeDataLayer → Set Variables → Beacon → Clear.
        # Scoping is the elementSelector on the click event (no custom-code condition).
        required = {
            DELEGATE_CORE_CLICK,
            DELEGATE_CUSTOM_CODE_ACTION,
            DELEGATE_SET_VARIABLES,
            DELEGATE_SEND_BEACON,
            DELEGATE_CLEAR_VARIABLES,
        }
    else:
        required = {
            DELEGATE_DATALAYER_PUSH,
            DELEGATE_SET_VARIABLES,
            DELEGATE_SEND_BEACON,
            DELEGATE_CLEAR_VARIABLES,
        }
        if str(rule.get("condition_source") or "").strip():
            required.add(CORE_CONDITIONS_CUSTOM_CODE)
        elif (
            str(rule.get("event_datalayer_name") or rule.get("event_key") or "")
            .strip()
            .lower()
            in _SHARED_DATALAYER_EVENT_KEYS
            and _synthesize_listen_condition_source(rule)
        ):
            required.add(CORE_CONDITIONS_CUSTOM_CODE)
    missing = required - delegate_ids
    if missing:
        return (
            f"Rule '{rule_name}' is missing required components: {', '.join(sorted(missing))}. "
            "Interaction heals require Event, Set Variables, Send Beacon, and Clear Variables."
        )

    for component in components:
        if _component_delegate_id(component) != DELEGATE_SEND_BEACON:
            continue
        settings = _component_settings(component)
        expected = build_send_beacon_settings(rule)
        if str(settings.get("type") or "") != str(expected.get("type") or ""):
            return (
                f"Rule '{rule_name}' Send Beacon type mismatch: "
                f"expected '{expected.get('type')}', got '{settings.get('type')}'."
            )
        for key in ("linkName", "linkType"):
            if key in expected and str(settings.get(key) or "") != str(expected.get(key) or ""):
                return (
                    f"Rule '{rule_name}' Send Beacon {key} mismatch: "
                    f"expected '{expected.get(key)}', got '{settings.get(key)}'."
                )
    return None


def _normalize_manifest_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): _normalize_manifest_json_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, list):
        return [_normalize_manifest_json_value(item) for item in value]
    if value is None:
        return None
    if isinstance(value, (bool, int, float)):
        return value
    return str(value)


def components_from_rule_payloads(
    component_payloads: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Convert planned rule component POST payloads into manifest-comparable rows."""
    rows: List[Dict[str, Any]] = []
    for payload in component_payloads:
        attrs = (payload.get("data") or {}).get("attributes") or {}
        delegate_id = str(attrs.get("delegate_descriptor_id") or "").strip()
        row: Dict[str, Any] = {
            "delegate_descriptor_id": delegate_id,
            "name": str(attrs.get("name") or ""),
            "order": attrs.get("order"),
        }
        settings = _component_settings({"attributes": attrs})
        if settings:
            row["settings"] = settings
        rows.append(row)
    return rows


def build_desired_rule_component_manifest(
    rule: Dict[str, Any],
    rule_id: str,
    extension_ids: Dict[str, str],
    data_elements_map: Dict[str, str],
    *,
    client_data_layer_key: str = "client-data-layer",
    global_page_beacon_exists: bool = True,
) -> List[Dict[str, Any]]:
    """Build the component manifest rows a heal deploy would create for a rule."""
    payloads = build_rule_component_payloads(
        rule,
        rule_id,
        extension_ids,
        data_elements_map,
        client_data_layer_key=client_data_layer_key,
        global_page_beacon_exists=global_page_beacon_exists,
    )
    return components_from_rule_payloads(payloads)


def canonicalize_component_manifest_rows(
    rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalize component manifest rows for stable equality checks."""
    normalized: List[Dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        entry: Dict[str, Any] = {
            "delegate_descriptor_id": str(row.get("delegate_descriptor_id") or "").strip(),
            "name": str(row.get("name") or "").strip(),
            "order": row.get("order"),
        }
        settings = row.get("settings")
        if settings:
            entry["settings"] = _normalize_manifest_json_value(settings)
        normalized.append(entry)
    normalized.sort(
        key=lambda item: (
            item.get("order") if item.get("order") is not None else -1,
            item["delegate_descriptor_id"],
            item["name"],
        )
    )
    return normalized


def rule_component_manifests_match(
    existing_rows: List[Dict[str, Any]],
    desired_rows: List[Dict[str, Any]],
) -> bool:
    """True when existing Reactor components already match the heal deploy intent."""
    return canonicalize_component_manifest_rows(existing_rows) == canonicalize_component_manifest_rows(
        desired_rows
    )


def components_for_deploy_manifest(
    components: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Serialize Reactor rule components for heal deploy_manifest storage."""
    rows: List[Dict[str, Any]] = []
    for component in components:
        attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
        delegate_id = str(attrs.get("delegate_descriptor_id") or "").strip()
        row: Dict[str, Any] = {
            "delegate_descriptor_id": delegate_id,
            "name": str(attrs.get("name") or ""),
            "order": attrs.get("order"),
        }
        settings = _component_settings(component)
        if settings:
            row["settings"] = settings
        rows.append(row)
    return rows


def inspect_rule_send_beacon_structure(
    components: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Parse Reactor rule components into a Send Beacon inspection report."""
    rows: List[Dict[str, Any]] = []
    send_beacon_settings: Dict[str, Any] = {}
    has_send_beacon = False

    for component in components:
        attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
        delegate_id = str(attrs.get("delegate_descriptor_id") or "").strip()
        rows.append(
            {
                "delegate_descriptor_id": delegate_id,
                "name": str(attrs.get("name") or ""),
                "order": attrs.get("order"),
            }
        )
        if delegate_id == DELEGATE_SEND_BEACON:
            has_send_beacon = True
            send_beacon_settings = _component_settings(component)

    return {
        "components": rows,
        "has_send_beacon": has_send_beacon,
        "send_beacon_settings": send_beacon_settings,
    }


def summarize_heal_send_beacon_plan(
    rules: List[Dict[str, Any]],
    *,
    global_page_beacon_exists: bool = True,
) -> Dict[str, Any]:
    """Summarize how many rules will receive Send Beacon actions in a heal deploy."""
    interaction_rules = 0
    pageload_rules = 0
    send_beacon_actions_planned = 0
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        if is_pageload_trigger(rule.get("trigger_type")):
            pageload_rules += 1
        else:
            interaction_rules += 1
        if rule_requires_send_beacon(
            rule,
            global_page_beacon_exists=global_page_beacon_exists,
        ):
            send_beacon_actions_planned += 1
    return {
        "total_rules": len([rule for rule in rules if isinstance(rule, dict)]),
        "interaction_rules": interaction_rules,
        "pageload_rules": pageload_rules,
        "send_beacon_actions_planned": send_beacon_actions_planned,
    }


def match_rules_by_name(
    rule_intents: List[Dict[str, Any]],
    rule_results: List[Dict[str, Any]],
) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Pair extracted rule intents with created/updated Reactor rule resources by name."""
    results_by_name: Dict[str, Dict[str, Any]] = {}
    for item in rule_results:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
        name = str(attrs.get("name") or "").strip()
        if name:
            results_by_name[name] = item

    pairs: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    for intent in rule_intents:
        if not isinstance(intent, dict):
            continue
        name = str(intent.get("name") or "").strip()
        result = results_by_name.get(name)
        if result is not None:
            pairs.append((intent, result))
    return pairs
