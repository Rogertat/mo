"""Application logging for Adobe Auto Heal verification status and runtime proof."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.audit.step_tracker import (
    STEP_VERIFICATION,
    resolve_audit_logger_for_original_audit,
)

logger = logging.getLogger("heal.status")

_VERIFICATION_BUCKETS = ("verified", "failed", "partial", "pending", "inconclusive", "other")


def _norm_status(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_")


def _row_verification_status(row: Dict[str, Any]) -> str:
    for key in ("verification_status", "proof_status", "status"):
        raw = _norm_status(row.get(key))
        if raw:
            return raw
    return ""


def _summarize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    layers = row.get("layers") if isinstance(row.get("layers"), dict) else {}
    errors = row.get("errors") if isinstance(row.get("errors"), list) else []
    return {
        "storage_key": row.get("storage_key") or row.get("row_key"),
        "scenario_id": row.get("scenario_id"),
        "source_url": row.get("source_url") or row.get("url"),
        "before_status": row.get("before_status"),
        "after_status": row.get("after_status"),
        "verification_status": _row_verification_status(row) or None,
        "proof_status": _norm_status(row.get("proof_status")) or None,
        "layers": layers or None,
        "errors": errors[:5] if errors else None,
        "beacon_count": len(row.get("beacon_urls") or []) if isinstance(row.get("beacon_urls"), list) else None,
        "analytics_proof": row.get("analytics_proof"),
    }


def _count_verification_statuses(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {bucket: 0 for bucket in _VERIFICATION_BUCKETS}
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = _row_verification_status(row)
        if status in {"verified", "pass", "passed"}:
            counts["verified"] += 1
        elif status in {"failed", "fail"}:
            counts["failed"] += 1
        elif status == "partial":
            counts["partial"] += 1
        elif status in {"pending", "verifying", "published_unverified"}:
            counts["pending"] += 1
        elif status in {"inconclusive", "unverifiable", "skipped"}:
            counts["inconclusive"] += 1
        elif status:
            counts["other"] += 1
    return counts


def _rows_from_results(row_results: Any) -> List[Dict[str, Any]]:
    if isinstance(row_results, dict):
        return [row for row in row_results.values() if isinstance(row, dict)]
    if isinstance(row_results, list):
        return [row for row in row_results if isinstance(row, dict)]
    return []


def _proof_rows_from_payload(proof: Any) -> List[Dict[str, Any]]:
    if not isinstance(proof, dict):
        return []
    for key in ("row_results", "rows"):
        rows = proof.get(key)
        if isinstance(rows, dict):
            return [row for row in rows.values() if isinstance(row, dict)]
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def _proof_failure_reason_from_payload(proof: Any) -> Optional[str]:
    if not isinstance(proof, dict):
        return None
    reason = str(proof.get("reason") or "").strip()
    if reason:
        return reason
    summary = proof.get("summary")
    parts: List[str] = []
    if isinstance(summary, dict):
        fail_count = int(summary.get("FAIL") or 0)
        low_conf = int(summary.get("LOW_CONFIDENCE") or 0)
        if fail_count:
            parts.append(f"{fail_count} row(s) failed proof")
        if low_conf:
            parts.append(
                f"{low_conf} row(s) low confidence (beacon matched without heal correlation)"
            )
    for row in _proof_rows_from_payload(proof):
        if str(row.get("status") or "").upper() == "PASS":
            continue
        label = row.get("row_key") or row.get("storage_key") or row.get("interaction_filter_key")
        detail = row.get("note") or row.get("status")
        if label or detail:
            parts.append(f"{label or 'row'}: {detail}")
            break
    return "; ".join(parts) if parts else None


def log_heal_verification_persisted(
    *,
    project_id: Optional[int],
    config_id: Optional[int] = None,
    implementation_id: Optional[str] = None,
    original_audit_id: Optional[int] = None,
    verification_audit_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    before_health_score: Optional[int] = None,
    after_health_score: Optional[int] = None,
    score_delta: Optional[int] = None,
    row_results: Any = None,
) -> Dict[str, Any]:
    """Log post-heal verification results persisted from the UI re-audit flow."""
    rows = _rows_from_results(row_results)
    counts = _count_verification_statuses(rows)
    summary = {
        "project_id": project_id,
        "config_id": config_id,
        "implementation_id": implementation_id,
        "original_audit_id": original_audit_id,
        "verification_audit_id": verification_audit_id,
        "actor_email": actor_email,
        "before_health_score": before_health_score,
        "after_health_score": after_health_score,
        "score_delta": score_delta,
        "row_count": len(rows),
        **counts,
    }

    level = logger.warning if counts["failed"] else logger.info
    level(
        "HEAL_VERIFY_PERSISTED project_id=%s config_id=%s implementation_id=%s "
        "original_audit_id=%s verification_audit_id=%s summary=%s",
        project_id,
        config_id,
        implementation_id,
        original_audit_id,
        verification_audit_id,
        summary,
    )

    for row in rows:
        row_summary = _summarize_row(row)
        row_status = _row_verification_status(row)
        row_logger = logger.warning if row_status in {"failed", "fail"} else logger.info
        row_logger(
            "HEAL_VERIFY_ROW project_id=%s implementation_id=%s storage_key=%r "
            "scenario_id=%r before_status=%r after_status=%r verification_status=%r detail=%s",
            project_id,
            implementation_id,
            row_summary.get("storage_key"),
            row_summary.get("scenario_id"),
            row_summary.get("before_status"),
            row_summary.get("after_status"),
            row_summary.get("verification_status"),
            row_summary,
        )

    audit_logger = resolve_audit_logger_for_original_audit(
        original_audit_id,
        project_id=project_id,
    )
    if audit_logger:
        audit_logger.log_audit_step(
            STEP_VERIFICATION,
            status="failure" if counts["failed"] else "success",
            reason=(
                f"{counts['failed']} row(s) failed verification"
                if counts["failed"]
                else None
            ),
            payload_samples=summary,
            evidence={
                "rows": [_summarize_row(row) for row in rows[:10]],
            },
        )

    return summary


def log_heal_runtime_proof_result(
    *,
    project_id: Optional[int] = None,
    original_audit_id: Optional[int] = None,
    heal_url: Optional[str] = None,
    skipped: bool = False,
    reason: Optional[str] = None,
    row_results: Any = None,
    auto_verify: bool = False,
) -> Dict[str, Any]:
    """Log browser runtime proof outcome (data layer + beacon layers per row)."""
    rows = _rows_from_results(row_results)
    counts = _count_verification_statuses(rows)
    summary = {
        "project_id": project_id,
        "original_audit_id": original_audit_id,
        "heal_url": heal_url,
        "skipped": skipped,
        "reason": reason,
        "auto_verify": auto_verify,
        "row_count": len(rows),
        **counts,
    }

    if skipped:
        logger.warning(
            "HEAL_PROOF_SKIPPED project_id=%s original_audit_id=%s url=%r reason=%r summary=%s",
            project_id,
            original_audit_id,
            heal_url,
            reason,
            summary,
        )
        return summary

    level = logger.warning if counts["failed"] else logger.info
    level(
        "HEAL_PROOF_SUMMARY project_id=%s original_audit_id=%s url=%r summary=%s",
        project_id,
        original_audit_id,
        heal_url,
        summary,
    )

    for row in rows:
        row_summary = _summarize_row(row)
        row_status = _row_verification_status(row)
        row_logger = logger.warning if row_status in {"failed", "fail"} else logger.info
        row_logger(
            "HEAL_PROOF_ROW project_id=%s storage_key=%r scenario_id=%r "
            "proof_status=%r layers=%s errors=%s",
            project_id,
            row_summary.get("storage_key"),
            row_summary.get("scenario_id"),
            row_summary.get("proof_status") or row_summary.get("verification_status"),
            row_summary.get("layers"),
            row_summary.get("errors"),
        )

    audit_logger = resolve_audit_logger_for_original_audit(
        original_audit_id,
        project_id=project_id,
    )
    if audit_logger:
        audit_logger.set_current_url(heal_url)
        audit_logger.log_audit_step(
            STEP_VERIFICATION,
            status="failure" if counts["failed"] else "success",
            url=heal_url,
            reason=reason,
            payload_samples=summary,
            evidence={
                "rows": [_summarize_row(row) for row in rows[:10]],
            },
        )

    return summary


def log_heal_orchestrator_status(
    *,
    project_id: Optional[int] = None,
    config_id: Optional[int] = None,
    implementation_id: Optional[str] = None,
    original_audit_id: Optional[int] = None,
    heal_status: Optional[str] = None,
    verification_status: Optional[str] = None,
    proof_ran: bool = False,
    rolled_back: bool = False,
    proof: Any = None,
) -> None:
    """Log canonical verification_status resolved after heal deploy + optional proof."""
    proof_summary = None
    if isinstance(proof, dict):
        proof_rows = _proof_rows_from_payload(proof)
        proof_summary = {
            "status": proof.get("status") or proof.get("verification_status"),
            "reason": _proof_failure_reason_from_payload(proof),
            "skipped": proof.get("skipped"),
            "row_count": len(proof_rows) if proof_rows else None,
        }

    summary = {
        "project_id": project_id,
        "config_id": config_id,
        "implementation_id": implementation_id,
        "original_audit_id": original_audit_id,
        "heal_status": heal_status,
        "verification_status": verification_status,
        "proof_ran": proof_ran,
        "rolled_back": rolled_back,
        "proof": proof_summary,
    }

    status_norm = _norm_status(verification_status)
    level = logger.warning if status_norm in {"proof_failed", "failed", "rolled_back"} else logger.info
    level(
        "HEAL_STATUS_RESOLVED project_id=%s config_id=%s implementation_id=%s summary=%s",
        project_id,
        config_id,
        implementation_id,
        summary,
    )


def log_heal_proof_job_result(
    *,
    job_id: Optional[str] = None,
    project_id: Optional[int] = None,
    config_id: Optional[int] = None,
    implementation_id: Optional[str] = None,
    heal_url: Optional[str] = None,
    verification_status: Optional[str] = None,
    driver_result: Any = None,
) -> None:
    """Log deferred proof job completion from the job worker."""
    summary = {
        "job_id": job_id,
        "project_id": project_id,
        "config_id": config_id,
        "implementation_id": implementation_id,
        "heal_url": heal_url,
        "verification_status": verification_status,
        "skipped": driver_result.get("skipped") if isinstance(driver_result, dict) else None,
        "reason": driver_result.get("reason") if isinstance(driver_result, dict) else None,
    }

    status_norm = _norm_status(verification_status)
    level = logger.warning if status_norm in {"proof_failed", "failed", "proof_inconclusive"} else logger.info
    level(
        "HEAL_PROOF_JOB project_id=%s job_id=%s implementation_id=%s summary=%s",
        project_id,
        job_id,
        implementation_id,
        summary,
    )


__all__ = [
    "log_heal_verification_persisted",
    "log_heal_runtime_proof_result",
    "log_heal_orchestrator_status",
    "log_heal_proof_job_result",
]
