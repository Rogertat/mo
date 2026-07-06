"""Application logging for Adobe Auto Heal prerequisite validation (UI blockers)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.audit_step_tracker import (
    STEP_VALIDATION,
    resolve_audit_logger_for_original_audit,
)

logger = logging.getLogger("heal.validation")


def log_heal_validation_result(
    *,
    project_id: Optional[int],
    original_audit_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    heal_url: Optional[str] = None,
    scenario_ids: Optional[List[str]] = None,
    goals_loaded: Optional[bool] = None,
    goals_configured: Optional[bool] = None,
    goals_auto_selectable: Optional[bool] = None,
    checks: Optional[List[Dict[str, Any]]] = None,
    heal_scope: Optional[Dict[str, Any]] = None,
    site_blocker_ids: Optional[List[str]] = None,
    launch_blocker_ids: Optional[List[str]] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
) -> Dict[str, Any]:
    """Write heal prerequisite validation checks to application logs."""
    checks = checks or []
    failed = [c for c in checks if not c.get("passed")]
    passed = [c for c in checks if c.get("passed")]

    summary = {
        "project_id": project_id,
        "original_audit_id": original_audit_id,
        "audit_session_id": audit_session_id,
        "heal_url": heal_url,
        "scenario_ids": scenario_ids or [],
        "goals_loaded": goals_loaded,
        "goals_configured": goals_configured,
        "goals_auto_selectable": goals_auto_selectable,
        "check_count": len(checks),
        "failed_count": len(failed),
        "passed_count": len(passed),
        "failed_check_ids": [str(c.get("id") or "") for c in failed if c.get("id")],
        "heal_scope": heal_scope,
        "site_blocker_ids": list(site_blocker_ids or []),
        "launch_blocker_ids": list(launch_blocker_ids or []),
        "actor_user_id": actor_user_id,
        "actor_email": actor_email,
    }

    if failed:
        logger.warning(
            "HEAL_VALIDATION_FAILED project_id=%s audit_id=%s session=%s url=%r summary=%s",
            project_id,
            original_audit_id,
            audit_session_id,
            heal_url,
            summary,
        )
        for check in failed:
            logger.warning(
                "HEAL_VALIDATION_BLOCKER project_id=%s audit_id=%s check_id=%s label=%r passed=false message=%r urls=%s",
                project_id,
                original_audit_id,
                check.get("id"),
                check.get("label"),
                check.get("message"),
                check.get("urls"),
            )
    else:
        logger.info(
            "HEAL_VALIDATION_PASSED project_id=%s audit_id=%s session=%s url=%r summary=%s",
            project_id,
            original_audit_id,
            audit_session_id,
            heal_url,
            summary,
        )

    audit_logger = resolve_audit_logger_for_original_audit(
        original_audit_id,
        project_id=project_id,
    )
    if audit_logger:
        audit_logger.set_current_url(heal_url)
        audit_logger.log_audit_step(
            STEP_VALIDATION,
            status="failure" if failed else "success",
            url=heal_url,
            reason="; ".join(
                str(c.get("message") or c.get("id") or "check failed") for c in failed
            )
            or None,
            payload_samples={
                "checks": checks,
                "summary": summary,
            },
            evidence={"failed_checks": failed, "passed_checks": passed},
        )

    return summary
