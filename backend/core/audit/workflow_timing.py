"""Performance timing for Audit → Diagnosis → Auto-Heal workflow stages."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlmodel import select

logger = logging.getLogger(__name__)

STAGE_AUDIT = "audit"
STAGE_DIAGNOSIS = "diagnosis"
STAGE_AUTO_HEAL = "auto_heal"

_STAGE_LABELS = {
    STAGE_AUDIT: "Audit",
    STAGE_DIAGNOSIS: "Diagnosis",
    STAGE_AUTO_HEAL: "Auto-Heal",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def format_duration_compact(seconds: float) -> str:
    """Compact duration for evidence_summary.scanning_time (e.g. 45s, 2m 20s, 1h 5m 3s)."""
    total = max(0, int(round(float(seconds) or 0.0)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def _duration_from_monotonic(start: float, end: float) -> Dict[str, float]:
    duration_ms = max(0.0, (end - start) * 1000.0)
    return {
        "duration_ms": round(duration_ms, 2),
        "duration_seconds": round(duration_ms / 1000.0, 3),
    }


def build_stage_metrics(
    *,
    stage: str,
    started_at: str,
    ended_at: str,
    start_monotonic: float,
    end_monotonic: float,
) -> Dict[str, Any]:
    durations = _duration_from_monotonic(start_monotonic, end_monotonic)
    return {
        "stage": stage,
        "label": _STAGE_LABELS.get(stage, stage),
        "started_at": started_at,
        "ended_at": ended_at,
        **durations,
    }


class AuditWorkflowTiming:
    """Track in-process timing for audit and diagnosis stages."""

    def __init__(
        self,
        *,
        audit_session_id: Optional[str] = None,
        audit_id: Optional[int] = None,
    ) -> None:
        self.audit_session_id = audit_session_id
        self.audit_id = audit_id
        self._workflow_started_at: Optional[str] = None
        self._workflow_start_monotonic: Optional[float] = None
        self._open_stage: Optional[str] = None
        self._open_stage_started_at: Optional[str] = None
        self._open_stage_start_monotonic: Optional[float] = None
        self._stages: Dict[str, Dict[str, Any]] = {}
        self._total: Optional[Dict[str, Any]] = None

    def start_workflow(self) -> None:
        if self._workflow_started_at is not None:
            return
        self._workflow_started_at = _utc_now_iso()
        self._workflow_start_monotonic = time.perf_counter()

    def start_stage(self, stage: str) -> None:
        if self._open_stage:
            self.end_stage(self._open_stage)
        self._open_stage = stage
        self._open_stage_started_at = _utc_now_iso()
        self._open_stage_start_monotonic = time.perf_counter()

    def end_stage(self, stage: Optional[str] = None) -> None:
        target = stage or self._open_stage
        if not target or self._open_stage != target:
            return
        if (
            self._open_stage_started_at is None
            or self._open_stage_start_monotonic is None
        ):
            return
        ended_at = _utc_now_iso()
        end_monotonic = time.perf_counter()
        self._stages[target] = build_stage_metrics(
            stage=target,
            started_at=self._open_stage_started_at,
            ended_at=ended_at,
            start_monotonic=self._open_stage_start_monotonic,
            end_monotonic=end_monotonic,
        )
        self._open_stage = None
        self._open_stage_started_at = None
        self._open_stage_start_monotonic = None

    def is_stage_open(self) -> bool:
        return self._open_stage is not None

    def open_stage_name(self) -> Optional[str]:
        return self._open_stage

    def finalize_total(self, *, includes_auto_heal: bool = False) -> Dict[str, Any]:
        if self._open_stage:
            self.end_stage(self._open_stage)

        started_at = self._workflow_started_at or _utc_now_iso()
        start_mono = self._workflow_start_monotonic or time.perf_counter()
        ended_at = _utc_now_iso()
        end_mono = time.perf_counter()

        if includes_auto_heal and STAGE_AUTO_HEAL in self._stages:
            heal = self._stages[STAGE_AUTO_HEAL]
            ended_at = heal.get("ended_at") or ended_at
            end_mono = start_mono + (heal.get("duration_ms", 0) / 1000.0)
            for stage_name in (STAGE_AUDIT, STAGE_DIAGNOSIS):
                stage = self._stages.get(stage_name)
                if stage:
                    end_mono = max(
                        end_mono,
                        start_mono + (stage.get("duration_ms", 0) / 1000.0),
                    )

        durations = _duration_from_monotonic(start_mono, end_mono)
        self._total = {
            "started_at": started_at,
            "ended_at": ended_at,
            "includes_auto_heal": includes_auto_heal,
            **durations,
        }
        return self.build_metrics(includes_auto_heal=includes_auto_heal)

    def build_metrics(self, *, includes_auto_heal: bool = False) -> Dict[str, Any]:
        metrics: Dict[str, Any] = {
            "workflow_started_at": self._workflow_started_at,
            STAGE_AUDIT: self._stages.get(STAGE_AUDIT),
            STAGE_DIAGNOSIS: self._stages.get(STAGE_DIAGNOSIS),
            STAGE_AUTO_HEAL: self._stages.get(STAGE_AUTO_HEAL),
            "total": self._total,
        }
        if metrics["total"] is None and self._workflow_started_at:
            metrics["total"] = {
                "started_at": self._workflow_started_at,
                "ended_at": None,
                "includes_auto_heal": includes_auto_heal,
                "duration_ms": None,
                "duration_seconds": None,
            }
        return metrics

    def persist(self) -> None:
        if not self.audit_id:
            return
        metrics = self.build_metrics(
            includes_auto_heal=STAGE_AUTO_HEAL in self._stages
        )
        persist_performance_metrics(self.audit_id, metrics)

    def log_metrics(
        self,
        app_logger: Optional[logging.Logger] = None,
        audit_logger: Any = None,
    ) -> None:
        metrics = self.build_metrics(
            includes_auto_heal=STAGE_AUTO_HEAL in self._stages
        )
        log_performance_metrics(
            metrics,
            audit_session_id=self.audit_session_id,
            audit_id=self.audit_id,
            app_logger=app_logger,
            audit_logger=audit_logger,
        )


def log_performance_metrics(
    metrics: Dict[str, Any],
    *,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    app_logger: Optional[logging.Logger] = None,
    audit_logger: Any = None,
) -> None:
    """Emit structured timing logs for troubleshooting and performance analysis."""
    log = app_logger or logger
    prefix = f"audit_session_id={audit_session_id} audit_id={audit_id}"

    for stage_key in (STAGE_AUDIT, STAGE_DIAGNOSIS, STAGE_AUTO_HEAL):
        stage = metrics.get(stage_key)
        if not stage:
            continue
        label = stage.get("label") or stage_key
        message = (
            f"PERF {label} Time: {stage.get('duration_ms')}ms "
            f"({stage.get('duration_seconds')}s) "
            f"[{stage.get('started_at')} -> {stage.get('ended_at')}] "
            f"({prefix})"
        )
        log.info(message)
        if audit_logger is not None:
            audit_logger.info(message)

    total = metrics.get("total") or {}
    if total.get("duration_ms") is not None:
        total_message = (
            f"PERF Total Processing Time: {total.get('duration_ms')}ms "
            f"({total.get('duration_seconds')}s) "
            f"includes_auto_heal={total.get('includes_auto_heal')} "
            f"[{total.get('started_at')} -> {total.get('ended_at')}] "
            f"({prefix})"
        )
        log.info(total_message)
        if audit_logger is not None:
            audit_logger.info(total_message)


def persist_performance_metrics(
    audit_id: int,
    metrics: Dict[str, Any],
    *,
    merge: bool = True,
) -> None:
    """Store timing metrics on the analytics_presence_audits execution record."""
    from database import get_db_session
    from models import AnalyticsPresenceAuditDB

    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is None:
            logger.warning(
                "Cannot persist performance metrics: audit_id=%s not found",
                audit_id,
            )
            return

        if merge and isinstance(audit.performance_metrics, dict):
            merged = dict(audit.performance_metrics)
            for key, value in metrics.items():
                if value is None:
                    continue
                if key == "total" and isinstance(value, dict) and isinstance(
                    merged.get("total"), dict
                ):
                    total_merged = dict(merged["total"])
                    total_merged.update(value)
                    merged["total"] = total_merged
                else:
                    merged[key] = value
            audit.performance_metrics = merged
        else:
            audit.performance_metrics = metrics

        # Keep evidence_summary.scanning_time aligned with real wall-clock total.
        total = (audit.performance_metrics or {}).get("total") or {}
        total_seconds = total.get("duration_seconds")
        if total_seconds is None and total.get("duration_ms") is not None:
            total_seconds = float(total["duration_ms"]) / 1000.0
        if total_seconds is not None:
            evidence = dict(audit.evidence_summary or {})
            evidence["scanning_time"] = format_duration_compact(float(total_seconds))
            evidence["duration_seconds"] = round(float(total_seconds), 3)
            audit.evidence_summary = evidence

        db.add(audit)
        db.commit()


def start_auto_heal_stage(
    audit_id: int,
    *,
    implementation_id: Optional[str] = None,
) -> None:
    """Begin Auto-Heal timing on the linked audit execution record."""
    from database import get_db_session
    from models import AnalyticsPresenceAuditDB

    started_at = _utc_now_iso()
    stage_payload = {
        "stage": STAGE_AUTO_HEAL,
        "label": _STAGE_LABELS[STAGE_AUTO_HEAL],
        "started_at": started_at,
        "ended_at": None,
        "duration_ms": None,
        "duration_seconds": None,
        "implementation_id": implementation_id,
        "_start_monotonic": time.perf_counter(),
    }

    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is None:
            logger.warning(
                "Cannot start Auto-Heal timing: audit_id=%s not found",
                audit_id,
            )
            return

        existing = dict(audit.performance_metrics or {})
        existing[STAGE_AUTO_HEAL] = stage_payload
        if not existing.get("workflow_started_at"):
            existing["workflow_started_at"] = started_at
        audit.performance_metrics = existing
        db.add(audit)
        db.commit()

    logger.info(
        "PERF Auto-Heal stage started audit_id=%s implementation_id=%s at %s",
        audit_id,
        implementation_id,
        started_at,
    )


def complete_auto_heal_stage(
    audit_id: int,
    *,
    success: bool = True,
    implementation_id: Optional[str] = None,
) -> None:
    """End Auto-Heal timing and update total processing time on the audit record."""
    from database import get_db_session
    from models import AnalyticsPresenceAuditDB

    ended_at = _utc_now_iso()
    end_monotonic = time.perf_counter()

    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is None:
            logger.warning(
                "Cannot complete Auto-Heal timing: audit_id=%s not found",
                audit_id,
            )
            return

        metrics = dict(audit.performance_metrics or {})
        heal_raw = dict(metrics.get(STAGE_AUTO_HEAL) or {})
        start_mono = heal_raw.pop("_start_monotonic", None)
        started_at = heal_raw.get("started_at") or metrics.get("workflow_started_at")

        if start_mono is not None and started_at:
            stage = build_stage_metrics(
                stage=STAGE_AUTO_HEAL,
                started_at=started_at,
                ended_at=ended_at,
                start_monotonic=float(start_mono),
                end_monotonic=end_monotonic,
            )
        else:
            stage = {
                "stage": STAGE_AUTO_HEAL,
                "label": _STAGE_LABELS[STAGE_AUTO_HEAL],
                "started_at": started_at,
                "ended_at": ended_at,
                "duration_ms": None,
                "duration_seconds": None,
            }

        stage["success"] = success
        if implementation_id:
            stage["implementation_id"] = implementation_id
        metrics[STAGE_AUTO_HEAL] = stage

        workflow_started_at = metrics.get("workflow_started_at")
        if workflow_started_at:
            try:
                workflow_start_dt = datetime.fromisoformat(
                    workflow_started_at.replace("Z", "+00:00")
                )
                total_ms = max(
                    0.0,
                    (datetime.now(timezone.utc) - workflow_start_dt).total_seconds()
                    * 1000.0,
                )
            except ValueError:
                total_ms = None
        else:
            total_ms = stage.get("duration_ms")

        if total_ms is not None:
            metrics["total"] = {
                "started_at": workflow_started_at,
                "ended_at": ended_at,
                "duration_ms": round(total_ms, 2),
                "duration_seconds": round(total_ms / 1000.0, 3),
                "includes_auto_heal": True,
            }

        audit.performance_metrics = metrics
        db.add(audit)
        db.commit()

    log_performance_metrics(
        metrics,
        audit_id=audit_id,
        app_logger=logger,
    )
