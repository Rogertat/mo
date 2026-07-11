"""Deploy-request download package (WBS 3.4) — pure, in-memory bundle builders.

Assembles a per-request "package" from data that ALREADY EXISTS (the deploy
request, its 3.3 re-checks = audit results, its activity-log trail = deploy log,
and the linked config's deploy execution log). It generates no new audit
content. Pure/DB-free so it's unit-testable; the route gathers the data
(read-only) and streams the zip. Nothing is persisted.
"""

from __future__ import annotations

import io
import json
import zipfile
from typing import Any, Dict, List, Optional

BUNDLE_VERSION = "1.0"

MANIFEST_NAME = "manifest.json"
SUMMARY_NAME = "summary.txt"


def build_deploy_bundle(
    *,
    deploy_request: Dict[str, Any],
    rechecks: Optional[List[Dict[str, Any]]] = None,
    activity_log: Optional[List[Dict[str, Any]]] = None,
    execution_log: Optional[Dict[str, Any]] = None,
    generated_at: str,
) -> Dict[str, Any]:
    """Assemble the structured bundle manifest from already-read data."""
    rechecks = rechecks or []
    activity_log = activity_log or []
    return {
        "bundle_version": BUNDLE_VERSION,
        "generated_at": generated_at,
        "deploy_request": deploy_request,
        "audit_results": {"count": len(rechecks), "rechecks": rechecks},
        "deploy_log": {"activity_count": len(activity_log), "activity": activity_log},
        "deploy_execution_log": execution_log,  # config-scoped; None when no config/log
    }


def render_summary_text(manifest: Dict[str, Any]) -> str:
    """Human-readable summary for the bundle's summary.txt."""
    req = manifest.get("deploy_request") or {}
    rechecks = (manifest.get("audit_results") or {}).get("rechecks") or []
    activity = (manifest.get("deploy_log") or {}).get("activity") or []
    exec_log = manifest.get("deploy_execution_log")

    lines: List[str] = [
        f"Deploy Request Bundle (v{manifest.get('bundle_version')})",
        f"Generated: {manifest.get('generated_at')}",
        "",
        f"Request #{req.get('id')} | project {req.get('project_id')} | "
        f"{req.get('deployment_type')} | status: {req.get('status')}",
        f"Requested by: {req.get('requested_by_email')} ({req.get('requested_by_role')})",
        f"Reviewed by: {req.get('reviewed_by_email')}  comment: {req.get('review_comment')}",
        f"Implementation id: {req.get('implementation_id')}",
        "",
        f"Audit results (re-checks): {len(rechecks)}",
    ]
    for rc in rechecks:
        lines.append(
            f"  - recheck #{rc.get('id')}: {rc.get('status')} "
            f"({rc.get('expected_signal')}) - {rc.get('summary')}"
        )
    lines += ["", f"Deploy log entries: {len(activity)}"]
    for a in activity:
        lines.append(
            f"  - {a.get('created_at')} {a.get('action')} "
            f"by {a.get('actor_email')}: {a.get('description')}"
        )
    lines.append("")
    if exec_log:
        lines.append(
            f"Deploy execution log: config {exec_log.get('config_id')} "
            f"(deployment_status: {exec_log.get('deployment_status')})"
        )
    else:
        lines.append("Deploy execution log: none")
    return "\n".join(lines)


def bundle_to_zip_bytes(manifest: Dict[str, Any]) -> bytes:
    """Package the manifest (+ a human summary) into an in-memory zip."""
    summary = render_summary_text(manifest)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(MANIFEST_NAME, json.dumps(manifest, indent=2, default=str))
        zf.writestr(SUMMARY_NAME, summary)
    return buf.getvalue()
