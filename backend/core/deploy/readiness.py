"""Per-area deploy readiness from the saved manifest (WBS 2.5).

Derives whether each area of the unified Web SDK deploy is ready — and whether it
ran live or simulated — from the saved ``completion_details`` manifest (cloud +
tags). Cloud/datastream areas flip from "simulated" to "live" automatically when
the manifest carries real (non-mock) ids.
"""

from __future__ import annotations

from typing import Any, Dict

from core.platform.aep_websdk.config import is_placeholder_datastream_id


def compute_deploy_readiness(manifest: Any) -> Dict[str, Any]:
    """Return per-area readiness + overall flags from a deploy manifest."""
    m = manifest if isinstance(manifest, dict) else {}
    tags = m.get("tags") if isinstance(m.get("tags"), dict) else {}

    cloud_mock = bool(m.get("mock"))
    tags_mock = bool(tags.get("mock"))

    schema_id = str(m.get("schema_id") or "")
    dataset_id = str(m.get("dataset_id") or "")
    datastream_id = str(m.get("datastream_id") or "")
    extension_id = str(m.get("extension_id") or tags.get("extension_id") or "")
    rule_ids = m.get("rule_ids") or tags.get("rule_ids") or {}
    library_id = str(m.get("library_id") or tags.get("library_id") or "")

    areas = [
        {
            "key": "cloud",
            "label": "Adobe cloud (schema + dataset)",
            "ready": bool(schema_id and dataset_id),
            "mock": cloud_mock,
        },
        {
            "key": "datastream",
            "label": "Data link (datastream)",
            "ready": bool(datastream_id),
            "mock": cloud_mock or is_placeholder_datastream_id(datastream_id),
        },
        {
            "key": "tags_extension",
            "label": "Web SDK extension",
            "ready": bool(extension_id),
            "mock": tags_mock,
        },
        {
            "key": "tags_rules",
            "label": "Web SDK rules",
            "ready": bool(rule_ids),
            "mock": tags_mock,
        },
        {
            "key": "publish",
            "label": "Build & publish",
            "ready": bool(library_id),
            "mock": tags_mock,
        },
    ]

    return {
        "areas": areas,
        "overall_ready": all(a["ready"] for a in areas),
        "all_live": all(a["ready"] and not a["mock"] for a in areas),
    }
