"""Normalized CDP interaction inventory (Phase 5 / E5-S1).

This layer persists discovered CDP interactions before execution so later action,
evidence, and journey phases can reference a stable interaction record.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional

from core.interaction.cdp.locators import build_cdp_locator


def build_cdp_inventory_id(
    *,
    page_url: str,
    interaction_filter_key: str,
    control: Optional[Dict[str, Any]] = None,
    locator_value: str = "",
) -> str:
    """Stable identity for one discovered interaction candidate."""
    control = control or {}
    raw = "|".join(
        [
            str(page_url or "").strip(),
            str(interaction_filter_key or "").strip().lower(),
            str(control.get("tag") or "").strip().lower(),
            str(control.get("selector") or locator_value or "").strip(),
            str(control.get("dom_path") or "").strip(),
            str(control.get("frame_path") or "").strip(),
            str(control.get("shadow_path") or "").strip(),
            str(control.get("href") or "").strip(),
            str(control.get("text") or control.get("aria_label") or "").strip(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def build_cdp_inventory_item(
    *,
    page_url: str,
    interaction_filter_key: str,
    category: str,
    action: str,
    discovery_source: str,
    control: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    title: str = "",
    classification_confidence: float = 1.0,
) -> Dict[str, Any]:
    """Build one normalized interaction inventory item."""
    control = dict(control or {})
    metadata = dict(metadata or {})
    locator = build_cdp_locator(control)
    selector = str(locator.get("selector") or "").strip()
    if selector and not metadata.get("selector"):
        metadata["selector"] = selector
        metadata["selector_unique"] = locator.get("selector_unique", True)
        metadata["selector_source"] = locator.get("selector_source") or "cdp_discovery"

    discovery_id = build_cdp_inventory_id(
        page_url=page_url,
        interaction_filter_key=interaction_filter_key,
        control=control,
        locator_value=selector,
    )
    label = str(
        metadata.get("control_label")
        or control.get("text")
        or control.get("aria_label")
        or title
        or interaction_filter_key
    ).strip()
    limitations = []
    if control.get("closed_shadow_root"):
        limitations.append("closed_shadow_root")
    if control.get("inaccessible_frame"):
        limitations.append("inaccessible_frame")
    signals: Dict[str, Any] = {
        "rule": "cdp_catalog_inventory",
        "category": str(category or "").strip(),
        "action": str(action or "").strip(),
    }
    for source in (
        control.get("classification_signals"),
        metadata.get("classification_signals"),
    ):
        if isinstance(source, dict) and source:
            signals.update({k: v for k, v in source.items() if v is not None})
    conf = classification_confidence
    if control.get("classification_confidence") is not None:
        try:
            conf = float(control.get("classification_confidence"))
        except (TypeError, ValueError):
            pass
    elif metadata.get("classification_confidence") is not None:
        try:
            conf = float(metadata.get("classification_confidence"))
        except (TypeError, ValueError):
            pass
    from core.interaction.metadata_log import stamp_canonical_element_metadata

    key = str(interaction_filter_key or "").strip().lower()
    stamped = stamp_canonical_element_metadata(
        metadata,
        filter_key=key,
        category=str(category or "").strip().lower(),
        control_present=True,
        action=str(action or "").strip(),
    )
    if not stamped.get("control_label") and label:
        stamped["control_label"] = label
    for field in ("tag", "href", "id", "aria_label", "placement_id"):
        if not stamped.get(field) and control.get(field):
            stamped[field] = control.get(field)

    return {
        "discovery_id": discovery_id,
        "page_url": str(page_url or "").strip(),
        "interaction_filter_key": key,
        "category": str(category or "").strip().lower(),
        "classification_confidence": float(conf or 0.0),
        "classification_signals": signals,
        "element": control,
        "element_metadata": stamped,
        "discovery_source": discovery_source,
        "locator": locator,
        "tracking_contract": None,
        "region_path": list(control.get("region_path") or []),
        "inventory_state": "discovered",
        "title": str(title or label).strip(),
        "limitations": limitations,
    }
