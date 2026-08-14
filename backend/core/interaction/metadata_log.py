"""Canonical interaction metadata for logs (all 71 keys x GTM / Launch / AEP).

Normalizes sparse ``element_metadata`` into a stable, human-readable shape and
formats it for interaction detail logs. Does not change PASS/FAIL scoring.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

_EMPTY_MARKERS = {"", "none", "n/a", "null", "undefined", "-"}


def _category_for_filter_key(filter_key: str) -> str:
    """Lazy import to avoid circular import via core.audit package init."""
    try:
        from core.audit.collectors.event_collector import category_for_filter_key

        return str(category_for_filter_key(filter_key) or "").strip().lower()
    except Exception:
        return ""


def _clean(value: Any, *, limit: int = 160) -> str:
    text = " ".join(str(value or "").split()).strip()
    if text.lower() in _EMPTY_MARKERS:
        return ""
    if len(text) > limit:
        return text[: max(0, limit - 1)] + "..."
    return text


def _first(*values: Any, limit: int = 160) -> str:
    for value in values:
        cleaned = _clean(value, limit=limit)
        if cleaned:
            return cleaned
    return ""


def _bool_present(row: Mapping[str, Any], meta: Mapping[str, Any]) -> str:
    if "control_present" in meta:
        return "yes" if bool(meta.get("control_present")) else "no"
    if "present" in meta:
        return "yes" if bool(meta.get("present")) else "no"
    status = str(row.get("status") or "").strip().upper()
    gap = str(row.get("gap_code") or "").strip().lower()
    if gap in {"interaction_not_on_page", "not_on_page"} or status == "INFO":
        # INFO coverage rows are usually "key not found" unless a selector exists.
        if _first(meta.get("selector"), meta.get("control_label"), meta.get("text")):
            return "yes"
        return "no"
    if _first(meta.get("selector"), meta.get("control_label"), meta.get("text"), meta.get("tag")):
        return "yes"
    return "unknown"


def normalize_interaction_metadata(
    row: Optional[Mapping[str, Any]] = None,
    *,
    platform: str = "",
    filter_key: str = "",
    category: str = "",
) -> Dict[str, str]:
    """Return a flat string dict of canonical metadata fields for logging/UI."""
    data = dict(row or {})
    meta = data.get("element_metadata") if isinstance(data.get("element_metadata"), Mapping) else {}
    meta = dict(meta or {})
    element = data.get("element") if isinstance(data.get("element"), Mapping) else {}
    locator = data.get("locator") if isinstance(data.get("locator"), Mapping) else {}

    key = _first(
        filter_key,
        data.get("interaction_filter_key"),
        meta.get("final_interaction_filter_key"),
        meta.get("runtime_interaction_filter_key"),
        meta.get("detected_interaction_filter_key"),
        meta.get("filter_key"),
    ).lower()
    cat = _first(
        category,
        data.get("category"),
        meta.get("category"),
        meta.get("taxonomy_category_key"),
        _category_for_filter_key(key),
    )
    plat = _first(
        platform,
        data.get("platform"),
        data.get("platform_id"),
        meta.get("platform"),
        meta.get("platform_id"),
    ).lower()
    label = _first(
        meta.get("control_label"),
        meta.get("text"),
        data.get("title"),
        element.get("text"),
        element.get("aria_label"),
        data.get("scenario_title"),
        key,
    )
    mapped = meta.get("mapped_interaction_keys") or data.get("mapped_interaction_keys") or []
    if isinstance(mapped, (list, tuple, set)):
        mapped_s = ",".join(sorted({_clean(x) for x in mapped if _clean(x)}))
    else:
        mapped_s = _clean(mapped)

    return {
        "key": key or "?",
        "category": cat or "?",
        "platform": plat or "?",
        "label": label or "(none)",
        "tag": _first(meta.get("tag"), element.get("tag")).upper(),
        "present": _bool_present(data, meta),
        "selector": _first(
            meta.get("selector"),
            locator.get("selector"),
            element.get("selector"),
            limit=200,
        ),
        "href": _first(meta.get("href"), element.get("href"), limit=200),
        "id": _first(meta.get("id"), element.get("id")),
        "aria_label": _first(meta.get("aria_label"), element.get("aria_label")),
        "placement_id": _first(meta.get("placement_id")),
        "section_heading": _first(
            meta.get("section_heading"),
            meta.get("nearest_heading"),
            meta.get("heading"),
        ),
        "action": _first(meta.get("action"), data.get("action"), meta.get("executed_as_filter_key")),
        "mapped_keys": mapped_s,
        "audit_uid": _first(
            meta.get("audit_uid"),
            meta.get("data-cdp-audit-uid"),
            element.get("audit_uid"),
        ),
        "engine": _first(meta.get("engine"), data.get("engine"), "unknown"),
    }


def stamp_canonical_element_metadata(
    metadata: Optional[Mapping[str, Any]],
    *,
    filter_key: str = "",
    category: str = "",
    platform_id: str = "",
    control_present: Optional[bool] = None,
    action: str = "",
) -> Dict[str, Any]:
    """Ensure element_metadata carries stable canonical fields for all platforms."""
    meta = dict(metadata or {})
    key = _first(filter_key, meta.get("filter_key")).lower()
    if key:
        meta["filter_key"] = key
        meta.setdefault("interaction_filter_key", key)
    cat = _first(category, meta.get("category"), _category_for_filter_key(key))
    if cat:
        meta["category"] = cat
        meta.setdefault("taxonomy_category_key", cat)
    plat = _first(platform_id, meta.get("platform_id"), meta.get("platform")).lower()
    if plat:
        meta["platform_id"] = plat
        meta["platform"] = plat
    if control_present is not None:
        meta["control_present"] = bool(control_present)
    if action:
        meta.setdefault("action", str(action))
    if not meta.get("control_label"):
        label = _first(meta.get("text"), meta.get("aria_label"), meta.get("title"))
        if label:
            meta["control_label"] = label
    return meta


def format_metadata_log_lines(
    row: Optional[Mapping[str, Any]] = None,
    *,
    stamp: str = "",
    indent: str = "            ",
    platform: str = "",
    include_header: bool = True,
) -> List[str]:
    """Render a neat METADATA block for one interaction (platform-agnostic)."""
    normalized = normalize_interaction_metadata(row, platform=platform)
    prefix = f"[{stamp}] {indent}" if stamp else indent
    lines: List[str] = []
    if include_header:
        lines.append(f"{prefix}--- METADATA ---")

    # Line 1: identity
    lines.append(
        f"{prefix}  key={normalized['key']} category={normalized['category']} "
        f"platform={normalized['platform']} present={normalized['present']}"
    )
    # Line 2: control surface
    label = normalized["label"].replace('"', "'")
    tag = normalized["tag"] or "-"
    lines.append(f'{prefix}  label="{label}" tag={tag}')
    # Line 3: locator
    selector = normalized["selector"] or "-"
    href = normalized["href"] or "-"
    lines.append(f"{prefix}  selector={selector}")
    lines.append(f"{prefix}  href={href}")
    # Line 4: optional attrs (always print for consistent scanning)
    lines.append(
        f"{prefix}  id={normalized['id'] or '-'} "
        f"aria_label={normalized['aria_label'] or '-'} "
        f"placement_id={normalized['placement_id'] or '-'}"
    )
    lines.append(
        f"{prefix}  section={normalized['section_heading'] or '-'} "
        f"action={normalized['action'] or '-'} "
        f"mapped_keys={normalized['mapped_keys'] or '-'} "
        f"uid={normalized['audit_uid'] or '-'} "
        f"engine={normalized['engine'] or '-'}"
    )
    return lines


def metadata_one_liner(
    row: Optional[Mapping[str, Any]] = None,
    *,
    platform: str = "",
    limit: int = 220,
) -> str:
    """Compact single-line metadata for dense lists."""
    n = normalize_interaction_metadata(row, platform=platform)
    parts = [
        f"key={n['key']}",
        f"cat={n['category']}",
        f"present={n['present']}",
        f"tag={n['tag'] or '-'}",
    ]
    if n["selector"]:
        parts.append(f"sel={n['selector']}")
    if n["placement_id"]:
        parts.append(f"place={n['placement_id']}")
    line = " ".join(parts)
    return line if len(line) <= limit else line[: limit - 1] + "..."


__all__ = [
    "format_metadata_log_lines",
    "metadata_one_liner",
    "normalize_interaction_metadata",
    "stamp_canonical_element_metadata",
]
