"""Read-only GTM heal preview fingerprint (Phase 6.3 — parity with AEP).

Fingerprints the deploy-relevant selection (scenario/row scope + planned event
names) so ``/gtm/trigger-implementation`` can reject stale UI plans with 409.
Preview writes nothing to Google Tag Manager.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

_FINGERPRINT_KEYS = (
    "scenario_ids",
    "row_keys",
    "event_names",
    "issue_types",
    "categories",
)


def plan_fingerprint(heal_plan: Optional[Dict[str, Any]]) -> str:
    """Stable sha256 over the plan's deploy-relevant content."""
    payload = {key: (heal_plan or {}).get(key) for key in _FINGERPRINT_KEYS}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_gtm_heal_plan(
    heal_context: Optional[Dict[str, Any]] = None,
    *,
    project_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Pure GTM heal plan summary used for preview + drift checks."""
    ctx = heal_context if isinstance(heal_context, dict) else {}
    heal_rows = [r for r in (ctx.get("heal_rows") or []) if isinstance(r, dict)]
    try:
        from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform

        heal_rows = stamp_heal_rows_for_platform(heal_rows, platform="gtm")
        if isinstance(heal_context, dict) and heal_rows:
            heal_context["heal_rows"] = heal_rows
    except Exception:  # noqa: BLE001 — preview must still fingerprint selection
        pass
    event_definitions: List[Dict[str, Any]] = []
    try:
        from core.platform.gtm.deploy_catalog import (
            build_gtm_event_definitions_from_heal_rows,
            build_gtm_event_definitions_from_project_data,
        )

        if isinstance(project_data, dict) and project_data:
            event_definitions = build_gtm_event_definitions_from_project_data(project_data)
        if not event_definitions:
            event_definitions = build_gtm_event_definitions_from_heal_rows(heal_rows)
    except Exception:  # noqa: BLE001 — preview must still fingerprint selection
        event_definitions = []

    event_names = sorted(
        {
            str(ed.get("event_name") or ed.get("datalayer_event_name") or "").strip()
            for ed in event_definitions
            if str(ed.get("event_name") or ed.get("datalayer_event_name") or "").strip()
        }
    )
    scenario_ids = [str(s).strip() for s in (ctx.get("scenario_ids") or []) if str(s).strip()]
    if not scenario_ids:
        scenario_ids = sorted(
            {
                str(r.get("scenario_id") or "").strip()
                for r in heal_rows
                if str(r.get("scenario_id") or "").strip()
            }
        )
    row_keys = [str(k).strip() for k in (ctx.get("row_keys") or []) if str(k).strip()]
    if not row_keys:
        row_keys = [
            str(r.get("row_key") or "").strip()
            for r in heal_rows
            if str(r.get("row_key") or "").strip()
        ]

    return {
        "scenario_ids": scenario_ids,
        "row_keys": row_keys,
        "event_names": event_names,
        "issue_types": list(ctx.get("issue_types") or []),
        "categories": list(ctx.get("categories") or []),
        "events_planned": len(event_definitions),
        "event_definitions": event_definitions,
    }


def build_gtm_heal_preview(
    heal_context: Optional[Dict[str, Any]] = None,
    *,
    project_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return preview payload including ``preview_fingerprint`` (no GTM writes)."""
    plan = build_gtm_heal_plan(heal_context, project_data=project_data)
    fingerprint = plan_fingerprint(plan)
    return {
        "flow": "gtm_heal_preview",
        "preview_fingerprint": fingerprint,
        "plan": {
            "scenario_ids": plan["scenario_ids"],
            "row_keys": plan["row_keys"],
            "event_names": plan["event_names"],
            "issue_types": plan["issue_types"],
            "categories": plan["categories"],
            "events_planned": plan["events_planned"],
        },
        "summary": {
            "events_planned": plan["events_planned"],
            "scenario_count": len(plan["scenario_ids"]),
            "row_count": len(plan["row_keys"]),
        },
    }


def assert_gtm_preview_fingerprint(
    heal_context: Dict[str, Any],
    fingerprint: str,
    *,
    project_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Recompute plan and raise ValueError when ``fingerprint`` no longer matches."""
    plan = build_gtm_heal_plan(heal_context, project_data=project_data)
    computed = plan_fingerprint(plan)
    if computed != str(fingerprint or "").strip():
        raise ValueError("gtm_heal_plan_drift")
    plan["preview_fingerprint"] = computed
    return plan


__all__ = [
    "plan_fingerprint",
    "build_gtm_heal_plan",
    "build_gtm_heal_preview",
    "assert_gtm_preview_fingerprint",
]
