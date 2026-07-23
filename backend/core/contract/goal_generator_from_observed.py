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

# Scroll filter key → subtype keywords the sample push must carry. Keeps the
# vertical scroll_depth contract from adopting a reveal/parallax push that
# happened to be captured last (its subtype gets baked into the Launch rule
# scope condition, which would then never match real vertical scrolling).
_SCROLL_FILTER_SUBTYPE_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "scroll": ("vertical", "depth"),
    "horizontal_scroll": ("horizontal",),
    "infinite_scroll": ("infinite",),
    "sticky_scroll": ("sticky",),
    "scroll_reveal_animation": ("reveal",),
    "parallax_scroll": ("parallax",),
}


def _push_subtype_text(push: Dict[str, Any]) -> str:
    """Extract the subtype/category literal from a nested or flat push payload."""
    for key, value in push.items():
        key_text = str(key or "").strip().lower()
        if not key_text or key_text in _EVENT_META_KEYS:
            continue
        if isinstance(value, dict) and value:
            nested = str(value.get("subtype") or value.get("category") or "").strip()
            if nested:
                return nested
    return str(push.get("subtype") or push.get("category") or "").strip()


def _scroll_subtype_match_score(
    push: Dict[str, Any],
    interaction_filter_key: str,
) -> int:
    """Score subtype fit for scroll/click pushes: 2 match, 1 neutral, 0 mismatch.

    Scroll uses keyword hints. Click filter keys use the site category literal
    map so a card_click row does not adopt a later Button click / Close profile
    push and bake the wrong Launch scope condition.
    """
    key = str(interaction_filter_key or "").strip().lower()
    keywords = _SCROLL_FILTER_SUBTYPE_KEYWORDS.get(key)
    if keywords:
        subtype = _push_subtype_text(push).lower()
        if not subtype:
            return 1
        return 2 if any(keyword in subtype for keyword in keywords) else 0

    from core.contract.blueprint.defaults import site_click_category_literal

    expected_category = site_click_category_literal(key).lower()
    if not expected_category:
        return 1
    subtype = _push_subtype_text(push).lower()
    if not subtype:
        return 1
    return 2 if subtype == expected_category or expected_category in subtype else 0


def _resolve_row_platform(row: Optional[Dict[str, Any]] = None) -> str:
    """Best-effort platform from a heal/audit row (defaults to adobe_launch)."""
    from core.contract.data_layer_globals import resolve_row_platform

    return resolve_row_platform(row)


def default_data_layer_namespace_for_platform(platform: str = "") -> str:
    """Platform default global when the site capture omitted ``namespace``."""
    from core.contract.data_layer_globals import default_namespace_for_platform

    return default_namespace_for_platform(platform)


def _namespace_preference_score(namespace: Any, platform: str = "") -> int:
    """Prefer the platform's primary global; keep custom site namespaces usable."""
    from core.contract.data_layer_globals import namespace_preference_score

    return namespace_preference_score(namespace, platform)


# Family-tagged events — skipped only when selecting a *different* interaction family.
_PAGE_FAMILY_EVENTS = frozenset(
    {
        "pageload",
        "pageview",
        "page_view",
        "web.webpagedetails.pageviews",
    }
)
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
    ("adobe_page_view", "page_load"),
    ("aep_page_view", "page_load"),
    ("ga4_page_view_coverage", "page_load"),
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


def _read_observed_candidates(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read namespace-aware capture envelopes, falling back to legacy raw pushes."""
    for source in (
        row,
        row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else None,
    ):
        if not isinstance(source, dict):
            continue
        observed = source.get("observed_contract")
        if not isinstance(observed, dict):
            continue
        for key in ("datalayer_candidates", "capture_entries"):
            entries = observed.get(key)
            if isinstance(entries, list):
                return [
                    dict(item)
                    for item in entries
                    if isinstance(item, dict) and isinstance(item.get("payload"), dict)
                ]
        pushes = observed.get("datalayer_pushes")
        if isinstance(pushes, list):
            return [
                {"index": index, "payload": dict(item)}
                for index, item in enumerate(pushes)
                if isinstance(item, dict)
            ]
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


def _build_row_provenance(
    row: Dict[str, Any],
    classification: Dict[str, Any],
    interaction_filter_key: str,
) -> Dict[str, Any]:
    from core.contract.provenance import (
        build_site_observed_provenance,
        legacy_provenance,
    )

    selected = classification.get("selected_candidate")
    payload = classification.get("selected_payload")
    if not isinstance(selected, dict) or not isinstance(payload, dict):
        return legacy_provenance()
    observed = row.get("observed_contract")
    if not isinstance(observed, dict):
        metadata = row.get("element_metadata")
        observed = metadata.get("observed_contract") if isinstance(metadata, dict) else {}
    observed = observed if isinstance(observed, dict) else {}
    metadata = row.get("element_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    capture_window = observed.get("capture_window")
    if not isinstance(capture_window, dict):
        capture_window = {}
    # Page-level audits may only have raw pushes; synthesize the window fields
    # required for site_observed publish authorization.
    if any(
        capture_window.get(key) is None
        for key in (
            "before_count",
            "after_count",
            "start_monotonic_ms",
            "end_monotonic_ms",
        )
    ):
        candidates = list(classification.get("candidates") or [])
        count = len(candidates) if candidates else 1
        capture_window = {
            "before_count": int(capture_window.get("before_count") or 0),
            "after_count": int(
                capture_window["after_count"]
                if capture_window.get("after_count") is not None
                else count
            ),
            "start_monotonic_ms": float(
                capture_window.get("start_monotonic_ms")
                if capture_window.get("start_monotonic_ms") is not None
                else 0.0
            ),
            "end_monotonic_ms": float(
                capture_window.get("end_monotonic_ms")
                if capture_window.get("end_monotonic_ms") is not None
                else float(max(count - 1, 0))
            ),
        }
    selection = dict(classification.get("selection") or {})
    element_context = row.get("element_context")
    element_context = element_context if isinstance(element_context, dict) else {}
    selector = str(
        metadata.get("selector")
        or element_context.get("selector")
        or ""
    ).strip()
    if selector:
        selection["selector"] = selector
    scenario_id = str(row.get("scenario_id") or observed.get("scenario_id") or "")
    source_url = str(
        row.get("source_url") or row.get("url") or observed.get("source_url") or ""
    )
    row_key = str(
        row.get("row_key")
        or row.get("storage_key")
        or observed.get("row_key")
        or scenario_id
        or ""
    )
    discovery_id = str(
        row.get("discovery_id")
        or metadata.get("discovery_id")
        or observed.get("discovery_id")
        or ""
    ).strip()
    if not discovery_id:
        # Infrastructure page-view rows have no element discovery id.
        from core.contract.provenance import normalize_route_scope

        route = normalize_route_scope(source_url) or scenario_id or "page_load"
        discovery_id = f"page_load:{route}"
    namespace = str(selected.get("namespace") or "").strip()
    if not namespace:
        # Prefer the platform default only when the site capture omitted namespace.
        # Observed values (adobeDataLayer, dataLayer, digitalData, …) always win.
        from core.contract.data_layer_globals import resolve_namespace

        namespace = resolve_namespace(platform=_resolve_row_platform(row))
    return build_site_observed_provenance(
        payload=payload,
        audit_session_id=str(
            row.get("audit_session_id") or observed.get("audit_session_id") or ""
        ),
        audit_id=row.get("audit_id", observed.get("audit_id")),
        scenario_id=scenario_id,
        row_key=row_key,
        discovery_id=discovery_id,
        source_url=source_url,
        interaction_filter_key=interaction_filter_key,
        data_layer_namespace=namespace,
        captured_at=str(selected.get("captured_at") or ""),
        capture_window=capture_window,
        candidate_evidence=list(classification.get("candidates") or []),
        selection=selection,
    )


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
    namespace: Any = None,
    platform: str = "",
) -> Tuple[int, int, int, int, int]:
    """Rank candidate pushes; higher tuple wins.

    Order: structured root > subtype match > platform namespace preference >
    event-name quality > recency.
    """
    family = _interaction_family(interaction_filter_key)
    event_name = _event_name_from_push(push)
    return (
        _push_structured_root_score(push, family),
        _scroll_subtype_match_score(push, interaction_filter_key),
        _namespace_preference_score(namespace, platform),
        _event_name_quality_score(event_name),
        int(recency_index),
    )


def select_site_interaction_push(
    pushes: List[Dict[str, Any]],
    interaction_filter_key: str = "",
    *,
    platform: str = "",
) -> Optional[Dict[str, Any]]:
    """Pick the best site interaction push for this interaction family.

    Prefers structured client data-layer payloads (nested roots + identifier event
    names) over flat beacon-synthesized labels such as GA4 ``Scroll Depth``.
    Recency breaks ties so the most recent equally-qualified push wins.
    """
    if not pushes:
        return None
    best: Optional[Dict[str, Any]] = None
    best_score: Optional[Tuple[int, int, int, int, int]] = None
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
            namespace=push.get("namespace"),
            platform=platform,
        )
        if best_score is None or score > best_score:
            best_score = score
            best = dict(push)
    return best


def classify_site_interaction_candidates(
    candidates: List[Dict[str, Any]],
    interaction_filter_key: str = "",
    *,
    platform: str = "",
) -> Dict[str, Any]:
    """Preserve and score every capture candidate with deterministic explanations."""
    family = _interaction_family(interaction_filter_key)
    from core.contract.provenance import sanitize_capture_value

    evidence: List[Dict[str, Any]] = []
    best_position: Optional[int] = None
    best_score: Optional[Tuple[int, int, int, int, int]] = None

    for position, candidate in enumerate(candidates or []):
        if not isinstance(candidate, dict):
            continue
        payload = candidate.get("payload")
        if not isinstance(payload, dict):
            payload = candidate
        payload = sanitize_capture_value(payload)
        if not isinstance(payload, dict):
            continue
        event_name = _event_name_from_push(payload)
        preexisting = candidate.get("capture_kind") == "existing"
        skipped = preexisting or _is_skipped_site_event(
            event_name, interaction_filter_key
        )
        recency = int(candidate.get("index", position) or 0)
        namespace = candidate.get("namespace")
        score = _site_push_priority(
            payload,
            interaction_filter_key,
            recency_index=recency,
            namespace=namespace,
            platform=platform,
        )
        item = {
            "index": recency,
            "namespace": namespace,
            "captured_at": candidate.get("captured_at"),
            "monotonic_ms": candidate.get("monotonic_ms"),
            "capture_kind": candidate.get("capture_kind"),
            "payload": payload,
            "event_name": event_name,
            "scores": {
                "family_match": not skipped,
                "structured_root": score[0],
                "subtype_match": score[1],
                "namespace_preference": score[2],
                "event_name_quality": score[3],
                "recency": score[4],
            },
            "selected": False,
            "rejection_reason": (
                "preexisting_outside_interaction_window"
                if preexisting
                else ("cross_family_or_noise" if skipped else None)
            ),
        }
        evidence.append(item)
        if not skipped and (best_score is None or score > best_score):
            best_score = score
            best_position = len(evidence) - 1

    if best_position is not None:
        evidence[best_position]["selected"] = True
        evidence[best_position]["rejection_reason"] = None
        for position, item in enumerate(evidence):
            if position != best_position and item["rejection_reason"] is None:
                item["rejection_reason"] = "lower_deterministic_score"

    selected = evidence[best_position] if best_position is not None else None
    return {
        "selected_payload": dict(selected["payload"]) if selected else None,
        "selected_candidate": dict(selected) if selected else None,
        "candidates": evidence,
        "selection": {
            "policy_version": "launch-contract-v1",
            "interaction_family": family,
            "selected_index": selected.get("index") if selected else None,
            "score_order": [
                "structured_root",
                "subtype_match",
                "namespace_preference",
                "event_name_quality",
                "recency",
            ],
        },
    }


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

    push = select_site_interaction_push(
        pushes,
        interaction_filter_key=filter_key,
        platform=platform,
    )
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
    candidates = _read_observed_candidates(row)
    if not candidates:
        return row

    from core.contract.goal_generator import contract_from_dict

    existing_raw = row.get("expected_contract")
    existing = (
        contract_from_dict(existing_raw)
        if isinstance(existing_raw, dict)
        else None
    )
    filter_key = _infer_interaction_filter_key(row)
    platform = _resolve_row_platform(row)
    classification = classify_site_interaction_candidates(
        candidates,
        interaction_filter_key=filter_key,
        platform=platform,
    )
    selected_payload = classification.get("selected_payload")
    preferred = prefer_site_contract(
        existing,
        [selected_payload] if isinstance(selected_payload, dict) else [],
        interaction_filter_key=filter_key,
        scenario_id=str(row.get("scenario_id") or "").strip() or None,
        platform=platform,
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
    preferred.provenance = _build_row_provenance(row, classification, filter_key)
    enriched["expected_contract"] = preferred.to_api_dict()
    enriched["contract_provenance"] = dict(preferred.provenance)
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
        candidates = _read_observed_candidates(row)
        if not candidates:
            continue

        filter_key = _infer_interaction_filter_key(row)
        platform = _resolve_row_platform(row)
        scenario_id = str(row.get("scenario_id") or "").strip() or None
        expected_event = _read_expected_event_name(row)
        category = str(row.get("category") or "").strip() or None
        issue_types = [category] if category else []

        # One best site push per heal row, while retaining the full scored evidence.
        classification = classify_site_interaction_candidates(
            candidates,
            interaction_filter_key=filter_key,
            platform=platform,
        )
        selected = classification.get("selected_payload")
        candidate_pushes = [selected] if selected is not None else []

        for push in candidate_pushes:
            contract = infer_contract_from_push(
                push,
                interaction_filter_key=filter_key,
                scenario_id=scenario_id,
                platform=platform,
                coarse_interaction=category,
                issue_types=issue_types,
                prefer_observed_event=prefer_observed_over_expected,
                expected_event_name=expected_event,
            )
            if contract is None:
                continue
            contract.provenance = _build_row_provenance(
                row,
                classification,
                filter_key,
            )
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
        if _read_observed_candidates(row):
            return True
    return False
