"""Structured audit logs for interaction discovery and probe crawls."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence

CRAWL_LOG_PREFIX = "INTERACTION_CRAWL"

# Pipeline stage → primary subtype keys (for crawl verification in logs).
_STAGE_SUBTYPE_KEYS: Dict[str, List[str]] = {
    "infrastructure_audit": ["page_load"],
    "discovery": [],
    "hover_probe": [
        "hover",
        "hover_animation",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
    ],
    "cta_tracking": [
        "button_click",
        "text_link",
        "logo_home",
        "cta",
        "hero_banner",
        "popup",
        "card_click",
    ],
    "form_tracking": ["form"],
    "scroll_depth": [
        "scroll",
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
    ],
    "interaction_probes": [
        "click_phone",
        "click_whatsapp",
        "dropdown",
        "location",
        "click_to_top",
        "image_click",
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
        "multi_select_dropdown",
        "tabs",
        "filters",
        "sort_selection",
        "category_selection",
        "modal_interaction",
        "alert_popup",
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
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    ],
    "internal_search": ["search"],
    "phone_whatsapp_probe": ["click_phone", "click_whatsapp"],
}

_SUBTYPE_TO_STAGE: Dict[str, str] = {}
for _stage, _keys in _STAGE_SUBTYPE_KEYS.items():
    for _key in _keys:
        # Prefer the first owning stage; phone/whatsapp keep their dedicated stage.
        if _key not in _SUBTYPE_TO_STAGE or _stage == "phone_whatsapp_probe":
            _SUBTYPE_TO_STAGE[_key] = _stage


def pipeline_stage_for_subtype(subtype_key: Optional[str]) -> str:
    """Map an interaction_filter_key to its pipeline stage for ATTEMPT/PROBE logs."""
    key = str(subtype_key or "").strip().lower()
    if not key:
        return "interaction_probes"
    return _SUBTYPE_TO_STAGE.get(key, "interaction_probes")

# Category 2 click subtypes that participate in discovery / CTA crawl logging.
_CLICK_SUBTYPE_KEYS = frozenset(
    {
        "button_click",
        "text_link",
        "logo_home",
        "click_phone",
        "click_whatsapp",
        "cta",
        "click_to_top",
        "card_click",
        "image_click",
    }
)

# Collector registry name → typical DOM source label.
_COLLECTOR_METHOD_LABELS: Dict[str, str] = {
    "link": "link_collector",
    "button": "button_collector",
    "form": "form_collector",
    "search": "search_collector",
    "image_link": "image_link_collector",
    "hover_subtype": "hover_subtype_collector",
    "scroll_signal": "scroll_signal_collector",
}


def _taxonomy_for_key(
    filter_key: Optional[str],
    session=None,
) -> Dict[str, Any]:
    key = str(filter_key or "").strip()
    if not key:
        return {
            "subtype_key": None,
            "subtype_label": None,
            "category_key": None,
            "category_label": None,
            "engine_gate": None,
        }
    try:
        from core.audit.interaction_filter_service import get_audit_interaction_filters

        filters = get_audit_interaction_filters(session)
        for item in filters.filter_keys:
            if item.key == key:
                return {
                    "subtype_key": item.key,
                    "subtype_label": item.label,
                    "category_key": item.taxonomy_category_key,
                    "category_label": item.taxonomy_category_label,
                    "engine_gate": item.engine_gate,
                    "execution_profile": item.execution_profile,
                }
    except Exception:
        pass
    return {"subtype_key": key}


def element_crawl_sample(
    item: Dict[str, Any],
    *,
    max_text_len: int = 80,
) -> Dict[str, Any]:
    """Trim a discovery or inventory row for log payloads."""
    element = item.get("element") if isinstance(item.get("element"), dict) else {}
    meta = (
        item.get("element_metadata")
        if isinstance(item.get("element_metadata"), dict)
        else {}
    )
    text = str(element.get("text") or "").strip()
    if len(text) > max_text_len:
        text = text[: max_text_len - 3] + "..."
    sample: Dict[str, Any] = {
        "tag": element.get("tag"),
        "selector": element.get("selector"),
        "href": element.get("href"),
        "text": text or None,
        "discovery_source": item.get("discovery_source"),
        "discovery_id": item.get("discovery_id"),
        "interaction_filter_key": item.get("interaction_filter_key"),
        "link_kind": meta.get("link_kind"),
        "placement_id": meta.get("placement_id"),
        "region_path": item.get("region_path"),
    }
    return {k: v for k, v in sample.items() if v not in (None, "", [])}


def log_interaction_crawl(
    audit_logger,
    event: str,
    *,
    url: Optional[str] = None,
    **fields: Any,
) -> None:
    if audit_logger is None:
        return
    payload: Dict[str, Any] = {"interaction_crawl": True, "event": event}
    if url:
        payload["url"] = url
    payload.update(fields)
    audit_logger.info(f"{CRAWL_LOG_PREFIX} {event}", data=payload)


def log_scoped_crawl_plan(
    audit_logger,
    *,
    url: str,
    interaction_scope: Optional[Sequence[str]],
    discovery_mode: str = "off",
    audit_type: str = "launch",
    session=None,
) -> None:
    """Log which taxonomy categories/subtypes and engines are in scope for this URL."""
    scope = list(interaction_scope or [])
    if not scope:
        log_interaction_crawl(
            audit_logger,
            "scope_plan",
            url=url,
            discovery_mode=discovery_mode,
            audit_type=audit_type,
            scoped=False,
            message="Full interaction audit (no interaction_scope restriction)",
        )
        return

    from core.audit.interaction_scope import engine_gates_for_scope

    gates = sorted(engine_gates_for_scope(scope, session) or [])
    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for key in scope:
        tax = _taxonomy_for_key(key, session)
        cat = tax.get("category_label") or tax.get("category_key") or "_uncategorized"
        by_category[str(cat)].append(tax)

    log_interaction_crawl(
        audit_logger,
        "scope_plan",
        url=url,
        discovery_mode=discovery_mode,
        audit_type=audit_type,
        scoped=True,
        interaction_scope=scope,
        engine_gates=gates,
        categories=[
            {
                "category_key": entries[0].get("category_key"),
                "category_label": category_label,
                "subtypes": entries,
            }
            for category_label, entries in sorted(by_category.items())
        ],
    )


def log_collector_crawl(
    audit_logger,
    *,
    url: str,
    collector_name: str,
    candidate_count: int,
    samples: Optional[List[Dict[str, Any]]] = None,
) -> None:
    method = _COLLECTOR_METHOD_LABELS.get(collector_name, f"{collector_name}_collector")
    log_interaction_crawl(
        audit_logger,
        "collector_run",
        url=url,
        collector=collector_name,
        method=method,
        candidate_count=candidate_count,
        samples=samples or [],
    )


def log_discovery_crawl_summary(
    audit_logger,
    *,
    url: str,
    discoveries: Sequence[Dict[str, Any]],
    interaction_scope: Optional[Sequence[str]] = None,
    discovery_mode: str = "off",
    session=None,
    max_samples_per_subtype: int = 3,
) -> None:
    """Log per-subtype (and category) discovery counts with collector sources and samples."""
    by_subtype: Dict[str, Dict[str, Any]] = {}
    by_collector: Dict[str, int] = defaultdict(int)
    unclassified = 0

    for item in discoveries:
        if not isinstance(item, dict):
            continue
        source = str(item.get("discovery_source") or "unknown")
        by_collector[source] += 1
        key = str(item.get("interaction_filter_key") or "").strip() or "_unclassified"
        if key == "_unclassified":
            unclassified += 1
        bucket = by_subtype.setdefault(
            key,
            {
                **_taxonomy_for_key(None if key == "_unclassified" else key, session),
                "count": 0,
                "collector_sources": defaultdict(int),
                "samples": [],
            },
        )
        if key != "_unclassified" and not bucket.get("subtype_key"):
            bucket.update(_taxonomy_for_key(key, session))
        bucket["count"] += 1
        bucket["collector_sources"][source] += 1
        if len(bucket["samples"]) < max_samples_per_subtype:
            bucket["samples"].append(element_crawl_sample(item))

    subtype_rows: List[Dict[str, Any]] = []
    by_category: Dict[str, int] = defaultdict(int)
    for key, row in sorted(by_subtype.items(), key=lambda kv: kv[0]):
        tax_key = row.get("category_key") or "_uncategorized"
        by_category[str(tax_key)] += row["count"]
        subtype_rows.append(
            {
                "subtype_key": None if key == "_unclassified" else key,
                "subtype_label": row.get("subtype_label"),
                "category_key": row.get("category_key"),
                "category_label": row.get("category_label"),
                "count": row["count"],
                "collector_sources": dict(row["collector_sources"]),
                "samples": row["samples"],
            }
        )

    log_interaction_crawl(
        audit_logger,
        "discovery_summary",
        url=url,
        discovery_mode=discovery_mode,
        interaction_scope=list(interaction_scope or []),
        total=len(discoveries),
        classified=len(discoveries) - unclassified,
        unclassified=unclassified,
        by_collector=dict(by_collector),
        by_category=dict(by_category),
        by_subtype=subtype_rows,
    )


def log_probe_crawl(
    audit_logger,
    *,
    url: Optional[str] = None,
    stage: str,
    subtype_key: str,
    method: str,
    matched_count: int,
    probed_count: int = 0,
    samples: Optional[List[Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
    session=None,
) -> None:
    """Log probe execution: subtype, crawl method (inventory vs dom), and sampled elements."""
    fields: Dict[str, Any] = {
        **_taxonomy_for_key(subtype_key, session),
        "stage": stage,
        "method": method,
        "matched_count": matched_count,
        "probed_count": probed_count,
        "samples": samples or [],
    }
    if extra:
        fields.update(extra)
    log_interaction_crawl(
        audit_logger,
        "probe_crawl",
        url=url,
        **fields,
    )


def log_pipeline_stage_crawl(
    audit_logger,
    *,
    url: str,
    stage: str,
    status: str,
    interaction_count: Optional[int] = None,
    skip_reason: Optional[str] = None,
    session=None,
) -> None:
    """Log audit pipeline stage run/skip with linked subtype keys."""
    subtype_keys = list(_STAGE_SUBTYPE_KEYS.get(stage, []))
    categories = []
    seen_cats: set[str] = set()
    for key in subtype_keys:
        tax = _taxonomy_for_key(key, session)
        cat = tax.get("category_key") or ""
        if cat and cat not in seen_cats:
            seen_cats.add(cat)
            categories.append(
                {
                    "category_key": tax.get("category_key"),
                    "category_label": tax.get("category_label"),
                }
            )
    log_interaction_crawl(
        audit_logger,
        "pipeline_stage",
        url=url,
        stage=stage,
        status=status,
        subtype_keys=subtype_keys,
        categories=categories,
        interaction_count=interaction_count,
        skip_reason=skip_reason,
    )


def inventory_samples(
    items: Sequence[Dict[str, Any]],
    *,
    limit: int = 3,
) -> List[Dict[str, Any]]:
    return [element_crawl_sample(item) for item in list(items)[:limit]]


def _group_inventory_by_subtype(
    inventory: Sequence[Dict[str, Any]],
    *,
    subtype_keys: Optional[Sequence[str]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    allowed = set(subtype_keys) if subtype_keys else None
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for item in inventory:
        if not isinstance(item, dict):
            continue
        key = str(item.get("interaction_filter_key") or "").strip()
        if not key:
            continue
        if allowed is not None and key not in allowed:
            continue
        groups[key].append(item)
    return dict(groups)


def log_inventory_subtype_probe_crawls(
    audit_logger,
    *,
    url: Optional[str] = None,
    stage: str,
    inventory: Sequence[Dict[str, Any]],
    method: str = "interaction_inventory",
    subtype_keys: Optional[Sequence[str]] = None,
    probed_count: Optional[int] = None,
    session=None,
) -> None:
    """Emit one probe_crawl log per subtype present in the interaction inventory."""
    if audit_logger is None:
        return
    groups = _group_inventory_by_subtype(inventory, subtype_keys=subtype_keys)
    if not groups:
        return
    for subtype_key in sorted(groups):
        items = groups[subtype_key]
        log_probe_crawl(
            audit_logger,
            url=url,
            stage=stage,
            subtype_key=subtype_key,
            method=method,
            matched_count=len(items),
            probed_count=probed_count if probed_count is not None else 0,
            samples=inventory_samples(items),
            session=session,
        )


def log_page_load_crawl(
    audit_logger,
    *,
    url: str,
    method: str = "page_navigation",
    tags_detected: Optional[Dict[str, Any]] = None,
    beacon_count: int = 0,
    extra: Optional[Dict[str, Any]] = None,
    session=None,
) -> None:
    """Category 1 — page lifecycle crawl verification log."""
    if audit_logger is None:
        return
    detected = tags_detected or {}
    has_signal = bool(beacon_count) or any(bool(v) for v in detected.values())
    fields: Dict[str, Any] = {
        "tags_detected": detected,
        "beacon_count": beacon_count,
    }
    if extra:
        fields.update(extra)
    log_probe_crawl(
        audit_logger,
        url=url,
        stage="infrastructure_audit",
        subtype_key="page_load",
        method=method,
        matched_count=1,
        probed_count=1 if has_signal else 0,
        extra=fields,
        session=session,
    )


def log_scroll_depth_crawl(
    audit_logger,
    *,
    url: str,
    scroll_result: Dict[str, Any],
    method: str = "page_scroll_milestones",
    session=None,
) -> None:
    """Category 4 — vertical scroll crawl verification log."""
    if audit_logger is None:
        return
    scroll_events = int(scroll_result.get("scroll_events_count") or 0)
    log_probe_crawl(
        audit_logger,
        url=url,
        stage="scroll_depth",
        subtype_key="scroll",
        method=method,
        matched_count=5,
        probed_count=scroll_events,
        extra={
            "result": scroll_result.get("result"),
            "scroll_events_count": scroll_events,
            "adobe_analytics_scroll_count": scroll_result.get(
                "adobe_analytics_scroll_count"
            ),
            "ga4_scroll_count": scroll_result.get("ga4_scroll_count"),
            "websdk_scroll_count": scroll_result.get("websdk_scroll_count"),
            "milestones": ["25%", "50%", "75%", "90%", "100%"],
        },
        session=session,
    )


def log_cta_click_completion_crawls(
    audit_logger,
    *,
    url: str,
    matched_by_subtype: Dict[str, int],
    probed_count: int,
    session=None,
) -> None:
    """Category 2 — log CTA click completion counts per heavy-click subtype."""
    if audit_logger is None or not matched_by_subtype:
        log_probe_crawl(
            audit_logger,
            url=url,
            stage="cta_tracking",
            subtype_key="cta",
            method="cta_click_sequence",
            matched_count=0,
            probed_count=probed_count,
            session=session,
        )
        return
    for subtype_key in sorted(matched_by_subtype):
        matched_count = int(matched_by_subtype.get(subtype_key) or 0)
        log_probe_crawl(
            audit_logger,
            url=url,
            stage="cta_tracking",
            subtype_key=subtype_key,
            method="cta_click_sequence",
            matched_count=matched_count,
            probed_count=min(probed_count, matched_count) if matched_count else 0,
            session=session,
        )
