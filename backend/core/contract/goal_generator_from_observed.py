"""Generate Define Goals metrics from observed adobeDataLayer pushes on heal rows."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from core.platform.launch.trigger_types import PATH_ROOT_DEFAULT_TRIGGER_LABEL, canonicalize_trigger_type
from core.contract.goal_generator import (
    generate_from_contract_dicts,
    generate_goal_tree_from_contracts,
)
from core.contract.payload_path_resolver import (
    extract_leaf_paths,
    infer_datalayer_root,
    paths_to_dimension_mappings,
)
from core.contract.comparator import _observed_event_names
from core.contract.generator import TrackingContract

logger = logging.getLogger(__name__)

SOURCE_OBSERVED_DATALAYER = "observed_datalayer"
SOURCE_SITE_CRAWLED = "site_crawled"
SOURCE_BLUEPRINT_FALLBACK = "blueprint_fallback"  # kept for logs/compat; fallback path disabled
SOURCE_NO_SITE_EVENT = "no_site_event"

# Always skip pure GTM container noise (not a site interaction contract).
_GTM_NOISE_EVENTS = frozenset(
    {
        "gtm.js",
        "gtm.dom",
        "gtm.load",
        "gtm.scrollDepth",
        "gtm.click",
    }
)

# Top-level keys that identify an event, not a payload root.
_EVENT_META_KEYS = frozenset({"event", "eventkey", "eventname", "event_name"})

# Identifier-style event names (camelCase / snake_case). Display labels like
# "Scroll Depth" score lower so beacon-synthesized GA4 names lose to real DL pushes.
_IDENTIFIER_EVENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# Family → preferred nested payload roots (generic across interaction types).
_FAMILY_STRUCTURED_ROOTS: Dict[str, frozenset] = {
    "scroll": frozenset({"scroll"}),
    "click": frozenset({"click", "clickinteraction", "internalcampaign", "cta"}),
    "form": frozenset({"form"}),
    "hover": frozenset({"hover", "hoverinteraction"}),
    "search": frozenset({"search", "input", "inputinteraction"}),
    "page_load": frozenset({"pageinfo", "page", "pageview"}),
}

# Family-tagged events — skipped only when selecting a *different* interaction family.
_PAGE_FAMILY_EVENTS = frozenset({"pageload", "pageview", "page_view"})
_SCROLL_FAMILY_EVENTS = frozenset(
    {"scrollinteraction", "scrolldepth", "scroll", "scroll_depth"}
)
_HOVER_FAMILY_EVENTS = frozenset({"hover", "hoverinteraction"})
_FORM_FAMILY_EVENTS = frozenset(
    {
        "formstart",
        "form_start",
        "formload",
        "form_load",
        "formsubmit",
        "form_submit",
        "formcomplete",
        "form_complete",
        "formvalidationerror",
        "form_validation_error",
        "fielderror",
        "field_error",
        "formerror",
        "form_error",
        "validationerror",
        "validation_error",
    }
)
_SEARCH_FAMILY_EVENTS = frozenset({"search", "site_search", "internal_search"})
_CLICK_FAMILY_EVENTS = frozenset(
    {"clickinteraction", "internalcampaignclick", "cta_click", "click"}
)

# Scenario id prefixes → interaction_filter_key when row lacks one.
_SCENARIO_FILTER_HINTS: Tuple[Tuple[str, str], ...] = (
    ("form_tracking_", "form"),
    ("scroll_depth", "scroll"),
    ("click_to_phone", "click_phone"),
    ("click_to_whatsapp", "click_whatsapp"),
    ("click_to_top", "click_to_top"),
    ("button_tracking", "cta"),
    ("button_click", "cta"),
    ("internal_search", "search"),
    ("site_search", "search"),
    ("hover_", "hover"),
)


def _read_observed_pushes(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read datalayer_pushes from row observed_contract or element_metadata."""
    for source in (row, row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else None):
        if not isinstance(source, dict):
            continue
        observed = source.get("observed_contract")
        if not isinstance(observed, dict):
            continue
        pushes = observed.get("datalayer_pushes")
        if isinstance(pushes, list):
            return [dict(item) for item in pushes if isinstance(item, dict)]
    return []


def _infer_interaction_filter_key(row: Dict[str, Any]) -> str:
    explicit = str(row.get("interaction_filter_key") or "").strip()
    if explicit:
        return explicit

    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    for prefix, filter_key in _SCENARIO_FILTER_HINTS:
        if scenario_id.startswith(prefix) or prefix.rstrip("_") in scenario_id:
            return filter_key

    category = str(row.get("category") or "").strip().lower()
    if "form" in category:
        return "form"
    if "scroll" in category:
        return "scroll"
    if "search" in category:
        return "search"
    if "hover" in category:
        return "hover"
    if "button" in category or "cta" in category or "click" in category:
        return "cta"
    if "page load" in category or "pageload" in category:
        return "page_load"
    return "cta"


def _event_name_from_push(push: Dict[str, Any]) -> str:
    names = _observed_event_names([push])
    return names[0] if names else ""


def _interaction_family(interaction_filter_key: str) -> str:
    """Map filter key → family used for site-event selection (all interaction types)."""
    key = str(interaction_filter_key or "").strip().lower()
    if not key:
        return "click"
    if key in {"page_load", "pageload"} or key.startswith("page_"):
        return "page_load"
    if key == "scroll" or key.startswith("scroll") or "scroll" in key:
        return "scroll"
    if key == "hover" or key.startswith("hover"):
        return "hover"
    if key == "form" or key.startswith("form") or key in {
        "text_input",
        "checkbox_selection",
        "radio_selection",
        "dropdown_selection",
        "file_upload",
        "date_picker",
        "social_login",
    }:
        return "form"
    if key == "search" or "search" in key:
        return "search"
    return "click"


def _is_skipped_site_event(
    event_name: str,
    interaction_filter_key: str = "",
) -> bool:
    """Skip GTM noise and cross-family events; allow each family's real site events."""
    name = str(event_name or "").strip()
    if not name:
        return True
    lowered = name.lower()
    if lowered.startswith("gtm.") or lowered in _GTM_NOISE_EVENTS:
        return True

    family = _interaction_family(interaction_filter_key)

    # Allow this family's events; skip clear other-family events so a click
    # does not pick up scrollDepth/pageLoad, etc.
    if family == "scroll":
        return lowered in (
            _PAGE_FAMILY_EVENTS
            | _HOVER_FAMILY_EVENTS
            | _FORM_FAMILY_EVENTS
            | _SEARCH_FAMILY_EVENTS
            | _CLICK_FAMILY_EVENTS
        )
    if family == "hover":
        return lowered in (
            _PAGE_FAMILY_EVENTS
            | _SCROLL_FAMILY_EVENTS
            | _FORM_FAMILY_EVENTS
            | _SEARCH_FAMILY_EVENTS
            | _CLICK_FAMILY_EVENTS
        )
    if family == "form":
        return lowered in (
            _PAGE_FAMILY_EVENTS
            | _SCROLL_FAMILY_EVENTS
            | _HOVER_FAMILY_EVENTS
            | _SEARCH_FAMILY_EVENTS
            | _CLICK_FAMILY_EVENTS
        )
    if family == "search":
        return lowered in (
            _PAGE_FAMILY_EVENTS
            | _SCROLL_FAMILY_EVENTS
            | _HOVER_FAMILY_EVENTS
            | _FORM_FAMILY_EVENTS
            | _CLICK_FAMILY_EVENTS
        )
    if family == "page_load":
        return lowered in (
            _SCROLL_FAMILY_EVENTS
            | _HOVER_FAMILY_EVENTS
            | _FORM_FAMILY_EVENTS
            | _SEARCH_FAMILY_EVENTS
            | _CLICK_FAMILY_EVENTS
        )
    # click / cta / phone / etc.
    return lowered in (
        _PAGE_FAMILY_EVENTS
        | _SCROLL_FAMILY_EVENTS
        | _HOVER_FAMILY_EVENTS
        | _FORM_FAMILY_EVENTS
        | _SEARCH_FAMILY_EVENTS
    )


def _push_structured_root_score(push: Dict[str, Any], family: str) -> int:
    """Higher score for nested client data-layer payload roots (not flat beacon synthetics)."""
    preferred = _FAMILY_STRUCTURED_ROOTS.get(family) or frozenset()
    has_any_root = False
    for key, value in push.items():
        key_text = str(key or "").strip()
        if not key_text or key_text.lower() in _EVENT_META_KEYS:
            continue
        if not isinstance(value, dict) or not value:
            continue
        has_any_root = True
        if key_text.lower() in preferred:
            return 100
    return 50 if has_any_root else 0


def _event_name_quality_score(event_name: str) -> int:
    """Prefer identifier event names over human display labels (e.g. 'Scroll Depth')."""
    name = str(event_name or "").strip()
    if not name:
        return 0
    if " " in name:
        return 0
    if _IDENTIFIER_EVENT_RE.match(name):
        return 20
    return 10


def _site_push_priority(
    push: Dict[str, Any],
    interaction_filter_key: str,
    *,
    recency_index: int,
) -> Tuple[int, int, int]:
    """Rank candidate pushes; higher tuple wins (structured root > name quality > recency)."""
    family = _interaction_family(interaction_filter_key)
    event_name = _event_name_from_push(push)
    return (
        _push_structured_root_score(push, family),
        _event_name_quality_score(event_name),
        int(recency_index),
    )


def select_site_interaction_push(
    pushes: List[Dict[str, Any]],
    interaction_filter_key: str = "",
) -> Optional[Dict[str, Any]]:
    """Pick the best site interaction push for this interaction family.

    Prefers structured client data-layer payloads (nested roots + identifier event
    names) over flat beacon-synthesized labels such as GA4 ``Scroll Depth``.
    Recency breaks ties so the most recent equally-qualified push wins.
    """
    if not pushes:
        return None
    best: Optional[Dict[str, Any]] = None
    best_score: Optional[Tuple[int, int, int]] = None
    for index, push in enumerate(pushes):
        if not isinstance(push, dict):
            continue
        event_name = _event_name_from_push(push)
        if _is_skipped_site_event(event_name, interaction_filter_key):
            continue
        score = _site_push_priority(
            push,
            interaction_filter_key,
            recency_index=index,
        )
        if best_score is None or score > best_score:
            best_score = score
            best = dict(push)
    return best


def prefer_site_contract(
    blueprint_contract: Optional[TrackingContract],
    pushes: List[Dict[str, Any]],
    *,
    interaction_filter_key: str = "",
    scenario_id: Optional[str] = None,
    platform: str = "adobe_launch",
    audit_logger: Any = None,
) -> Optional[TrackingContract]:
    """Build expected contract from the website's observed push only (all interactions).

    Works for click, form, scroll, hover, search, and page_load. Hardcoded blueprint
    event names are not used — see commented fallback blocks below.
    """
    filter_key = str(
        interaction_filter_key
        or (blueprint_contract.interaction_filter_key if blueprint_contract else "")
        or "cta"
    ).strip()
    sid = scenario_id or (blueprint_contract.scenario_id if blueprint_contract else None)
    blueprint_event = str(
        (blueprint_contract.datalayer_event_name if blueprint_contract else "") or ""
    ).strip()

    push = select_site_interaction_push(pushes, interaction_filter_key=filter_key)
    if push is None:
        _log_expected_event_source(
            source=SOURCE_NO_SITE_EVENT,
            event_name="(none)",
            blueprint_event=blueprint_event,
            filter_key=filter_key,
            scenario_id=sid,
            audit_logger=audit_logger,
        )
        # Blueprint fallback disabled — do not use hardcoded contract when site
        # did not fire a usable interaction push.
        # return blueprint_contract
        return None

    plat = str(
        (blueprint_contract.platform if blueprint_contract else None) or platform
    ).strip() or "adobe_launch"

    site_contract = infer_contract_from_push(
        push,
        interaction_filter_key=filter_key,
        scenario_id=sid,
        platform=plat,
        coarse_interaction=(
            blueprint_contract.coarse_interaction if blueprint_contract else None
        ),
        issue_types=list(blueprint_contract.issue_types or []) if blueprint_contract else [],
        prefer_observed_event=True,
    )
    if site_contract is None:
        _log_expected_event_source(
            source=SOURCE_NO_SITE_EVENT,
            event_name="(none)",
            blueprint_event=blueprint_event,
            filter_key=filter_key,
            scenario_id=sid,
            audit_logger=audit_logger,
        )
        # Blueprint fallback disabled.
        # return blueprint_contract
        return None

    site_event = str(site_contract.datalayer_event_name or "").strip()
    _log_expected_event_source(
        source=SOURCE_SITE_CRAWLED,
        event_name=site_event,
        blueprint_event=blueprint_event,
        filter_key=filter_key,
        scenario_id=sid,
        audit_logger=audit_logger,
    )
    return site_contract


def _print_to_main_logs(message: str, payload: Optional[Dict[str, Any]] = None) -> None:
    """Always print site-event contract lines into logs/main/ (application run log)."""
    from datetime import datetime

    from monitoring.logging_config import get_current_run_log_path, get_main_logs_dir

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} - site_event_contract - INFO - {message}"
    if payload:
        try:
            import json

            line = f"{line} | Data: {json.dumps(payload, default=str)}"
        except Exception:
            line = f"{line} | Data: {payload}"

    # Console (and any process capture of stdout)
    print(line, flush=True)

    target = get_current_run_log_path()
    if target is None:
        main_dir = get_main_logs_dir()
        target = main_dir / f"site_event_contract_{datetime.now().strftime('%Y%m%d')}.log"

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except Exception as exc:
        logger.debug("Failed writing site-event log to %s: %s", target, exc)


def _log_expected_event_source(
    *,
    source: str,
    event_name: str,
    blueprint_event: str = "",
    filter_key: str = "",
    scenario_id: Optional[str] = None,
    audit_logger: Any = None,
) -> None:
    """Record whether expected event came from the live site crawl (no blueprint fallback)."""
    payload = {
        "expected_event_source": source,
        "expected_event_name": event_name,
        "blueprint_fallback_event": blueprint_event or None,
        "interaction_filter_key": filter_key or None,
        "scenario_id": scenario_id,
        "site_event_crawled": source == SOURCE_SITE_CRAWLED,
        "blueprint_fallback_disabled": True,
    }
    if source == SOURCE_SITE_CRAWLED:
        message = (
            f"Expected event crawled from site: '{event_name}'"
            + (f" (ignored blueprint '{blueprint_event}')" if blueprint_event else "")
            + (f" | filter={filter_key}" if filter_key else "")
            + (f" | scenario={scenario_id}" if scenario_id else "")
        )
    else:
        message = (
            f"No usable site interaction event crawled"
            + " (blueprint fallback disabled)"
            + (f" | ignored_blueprint='{blueprint_event}'" if blueprint_event else "")
            + (f" | filter={filter_key}" if filter_key else "")
            + (f" | scenario={scenario_id}" if scenario_id else "")
        )

    # Always land in logs/main/ (current application_*.log when ENABLE_LOGS is on).
    _print_to_main_logs(message, payload)

    if audit_logger is not None:
        try:
            audit_logger.info(message, payload)
        except TypeError:
            audit_logger.info("%s", message)
    else:
        logger.info("%s", message)


def apply_site_observed_to_heal_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Overwrite expected_contract from observed site pushes when present.

    Blueprint fallback is disabled: if the site did not fire a usable interaction
    push, do not keep/invent a hardcoded expected_contract for heal.
    """
    if not isinstance(row, dict):
        return row
    pushes = _read_observed_pushes(row)
    if not pushes:
        return row

    from core.contract.goal_generator import contract_from_dict

    existing_raw = row.get("expected_contract")
    existing = (
        contract_from_dict(existing_raw)
        if isinstance(existing_raw, dict)
        else None
    )
    filter_key = _infer_interaction_filter_key(row)
    preferred = prefer_site_contract(
        existing,
        pushes,
        interaction_filter_key=filter_key,
        scenario_id=str(row.get("scenario_id") or "").strip() or None,
        audit_logger=None,
    )
    if preferred is None:
        # Blueprint fallback disabled — drop hardcoded expected_contract.
        # return row
        enriched = dict(row)
        enriched.pop("expected_contract", None)
        if filter_key:
            enriched["interaction_filter_key"] = filter_key
        return enriched
    enriched = dict(row)
    enriched["interaction_filter_key"] = filter_key or preferred.interaction_filter_key
    enriched["expected_contract"] = preferred.to_api_dict()
    return enriched


def _trigger_type_for_root(root: str, interaction_filter_key: str) -> str:
    root_key = str(root or "").strip().lower()
    label = PATH_ROOT_DEFAULT_TRIGGER_LABEL.get(root_key)
    if label:
        return label

    filter_key = str(interaction_filter_key or "").strip().lower()
    if filter_key == "form":
        return "Focus"
    if filter_key == "scroll":
        return "Scroll"
    if filter_key == "page_load":
        return "Page Load"
    if filter_key in {"search", "hover"}:
        return "Click"
    return "Click"


def _beacon_type_for_trigger(trigger_label: str) -> str:
    canonical = canonicalize_trigger_type(trigger_label)
    if canonical == "pageload":
        return "page"
    return "link"


def infer_contract_from_push(
    push: Dict[str, Any],
    *,
    interaction_filter_key: str,
    scenario_id: Optional[str] = None,
    platform: str = "adobe_launch",
    coarse_interaction: Optional[str] = None,
    issue_types: Optional[List[str]] = None,
    prefer_observed_event: bool = True,
    expected_event_name: Optional[str] = None,
) -> Optional[TrackingContract]:
    """Build a TrackingContract from one observed data layer push."""
    if not isinstance(push, dict):
        return None

    observed_event = _event_name_from_push(push)
    if not observed_event:
        return None

    event_name = observed_event
    if (
        prefer_observed_event
        and expected_event_name
        and str(expected_event_name).strip()
        and str(expected_event_name).strip().lower() != observed_event.lower()
    ):
        event_name = observed_event

    paths = extract_leaf_paths(push)
    root = infer_datalayer_root(paths, push)
    dimension_mappings = paths_to_dimension_mappings(paths)
    trigger_label = _trigger_type_for_root(root, interaction_filter_key)

    return TrackingContract(
        interaction_filter_key=interaction_filter_key,
        platform=platform,
        expected_datalayer_push=dict(push),
        datalayer_event_name=event_name,
        datalayer_root=root,
        event_trigger_type=trigger_label,
        beacon_type=_beacon_type_for_trigger(trigger_label),
        dimension_mappings=dimension_mappings,
        required_field_paths=list(paths),
        scenario_id=scenario_id,
        coarse_interaction=coarse_interaction,
        issue_types=list(issue_types or []),
    )


def _read_expected_event_name(row: Dict[str, Any]) -> Optional[str]:
    for source in (row, row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else None):
        if not isinstance(source, dict):
            continue
        expected = source.get("expected_contract")
        if isinstance(expected, dict):
            name = str(expected.get("datalayer_event_name") or "").strip()
            if name:
                return name
    return None


def infer_contracts_from_heal_rows(
    heal_rows: List[Dict[str, Any]],
    *,
    prefer_observed_over_expected: bool = True,
) -> List[TrackingContract]:
    """Infer tracking contracts from observed datalayer_pushes on heal rows."""
    contracts: List[TrackingContract] = []
    seen: Set[Tuple[str, str, str]] = set()

    for row in heal_rows:
        if not isinstance(row, dict):
            continue
        pushes = _read_observed_pushes(row)
        if not pushes:
            continue

        filter_key = _infer_interaction_filter_key(row)
        scenario_id = str(row.get("scenario_id") or "").strip() or None
        expected_event = _read_expected_event_name(row)
        category = str(row.get("category") or "").strip() or None
        issue_types = [category] if category else []

        # One best site push per heal row — avoid GA4/display-label synthetics
        # generating parallel contracts alongside the real client data-layer event.
        selected = select_site_interaction_push(pushes, interaction_filter_key=filter_key)
        candidate_pushes = [selected] if selected is not None else []

        for push in candidate_pushes:
            contract = infer_contract_from_push(
                push,
                interaction_filter_key=filter_key,
                scenario_id=scenario_id,
                coarse_interaction=category,
                issue_types=issue_types,
                prefer_observed_event=prefer_observed_over_expected,
                expected_event_name=expected_event,
            )
            if contract is None:
                continue
            dedupe_key = (
                str(contract.interaction_filter_key or "").lower(),
                str(contract.datalayer_event_name or "").lower(),
                "|".join(sorted(contract.required_field_paths or [])),
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            contracts.append(contract)

    return contracts


def generate_from_observed_heal_rows(
    heal_rows: List[Dict[str, Any]],
    *,
    prefer_observed_over_expected: bool = True,
    dedupe: bool = True,
) -> Dict[str, Any]:
    """Build Define Goals tree from observed data layer pushes on heal rows."""
    contracts = infer_contracts_from_heal_rows(
        heal_rows,
        prefer_observed_over_expected=prefer_observed_over_expected,
    )
    if not contracts:
        return {
            "metrics": [],
            "goals": [],
            "source": SOURCE_OBSERVED_DATALAYER,
            "metric_count": 0,
        }

    contract_dicts = [contract.to_api_dict() for contract in contracts]
    result = generate_from_contract_dicts(contract_dicts, dedupe=dedupe)

    for metric in result.get("metrics") or []:
        if isinstance(metric, dict):
            metadata = dict(metric.get("metadata") or {})
            metadata["source"] = SOURCE_OBSERVED_DATALAYER
            metric["metadata"] = metadata

    goals = generate_goal_tree_from_contracts(contracts, dedupe=dedupe)
    return {
        "metrics": result.get("metrics") or [],
        "goals": goals,
        "source": SOURCE_OBSERVED_DATALAYER,
        "metric_count": len(result.get("metrics") or []),
    }


def heal_rows_have_observed_pushes(heal_rows: List[Dict[str, Any]]) -> bool:
    """Return True when any heal row carries non-empty observed datalayer_pushes."""
    for row in heal_rows:
        if _read_observed_pushes(row):
            return True
    return False
