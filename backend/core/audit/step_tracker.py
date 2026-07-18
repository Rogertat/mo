"""Structured audit pipeline step tracking for observability and failure diagnosis."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

STEP_PAGE_LOAD = "page_load"
STEP_INTERACTION_DETECTION = "interaction_detection"
STEP_DATA_LAYER_CAPTURE = "data_layer_capture"
STEP_BEACON_CAPTURE = "beacon_capture"
STEP_VALIDATION = "validation"
STEP_AUTO_HEAL = "auto_heal"
STEP_VERIFICATION = "verification"

STEP_LABELS: Dict[str, str] = {
    STEP_PAGE_LOAD: "Page Load",
    STEP_INTERACTION_DETECTION: "Interaction Detection",
    STEP_DATA_LAYER_CAPTURE: "Data Layer Capture",
    STEP_BEACON_CAPTURE: "Beacon Capture",
    STEP_VALIDATION: "Validation",
    STEP_AUTO_HEAL: "Auto Heal",
    STEP_VERIFICATION: "Verification",
}

STEP_ORDER: List[str] = [
    STEP_PAGE_LOAD,
    STEP_INTERACTION_DETECTION,
    STEP_DATA_LAYER_CAPTURE,
    STEP_BEACON_CAPTURE,
    STEP_VALIDATION,
    STEP_AUTO_HEAL,
    STEP_VERIFICATION,
]

STATUS_SUCCESS = "success"
STATUS_FAILURE = "failure"
STATUS_SKIPPED = "skipped"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_text(value: Any, *, max_len: int = 300) -> str:
    try:
        text = "" if value is None else str(value)
    except Exception:
        return "(unavailable)"
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def trim_payload_sample(
    value: Any,
    *,
    depth: int = 3,
    max_str_len: int = 300,
    max_list_items: int = 3,
) -> Any:
    """Trim payloads so audit log JSON stays bounded."""
    if depth <= 0:
        return _trim_text(value, max_len=max_str_len)
    if value is None:
        return None
    if isinstance(value, (str, bytes)):
        raw = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
        return _trim_text(raw, max_len=max_str_len)
    if isinstance(value, (int, float, bool)):
        return value
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for key in list(value.keys())[:20]:
            out[str(key)] = trim_payload_sample(
                value[key],
                depth=depth - 1,
                max_str_len=max_str_len,
                max_list_items=max_list_items,
            )
        return out
    if isinstance(value, (list, tuple, set)):
        seq = list(value)
        trimmed = [
            trim_payload_sample(item, depth=depth - 1, max_str_len=max_str_len, max_list_items=max_list_items)
            for item in seq[:max_list_items]
        ]
        if len(seq) > max_list_items:
            trimmed.append(f"<truncated {len(seq) - max_list_items} item(s)>")
        return trimmed
    return _trim_text(value, max_len=max_str_len)


def sample_beacon_urls(urls: Optional[List[str]], *, max_items: int = 3) -> List[str]:
    samples: List[str] = []
    for url in urls or []:
        if not url:
            continue
        samples.append(_trim_text(url, max_len=400))
        if len(samples) >= max_items:
            break
    return samples


def sample_data_layer_pushes(pushes: Optional[List[Dict[str, Any]]], *, max_items: int = 3) -> List[Any]:
    samples: List[Any] = []
    for push in pushes or []:
        if not isinstance(push, dict):
            continue
        samples.append(trim_payload_sample(push))
        if len(samples) >= max_items:
            break
    return samples


def summarize_interaction_detection(
    *,
    cta_results: Optional[Dict[str, Any]] = None,
    form_results: Optional[Dict[str, Any]] = None,
    probe_scenarios: Optional[List[Dict[str, Any]]] = None,
    scroll_results: Optional[Dict[str, Any]] = None,
    scroll_subtype_scenarios: Optional[List[Dict[str, Any]]] = None,
    search_scenarios: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build a compact interaction-detection summary for audit step logs."""
    scroll_ran = scroll_results is not None or bool(scroll_subtype_scenarios)
    summary: Dict[str, Any] = {
        "cta_ran": cta_results is not None,
        "form_ran": form_results is not None,
        "scroll_ran": scroll_ran,
        "probe_count": len(probe_scenarios or []),
        "search_probe_count": len(search_scenarios or []),
    }
    if cta_results:
        summary.update(
            {
                "cta_total_interactions": cta_results.get("total_interactions", 0),
                "cta_successful_interactions": cta_results.get("successful_interactions", 0),
                "cta_failed_interactions": cta_results.get("failed_interactions", 0),
            }
        )
    if form_results:
        summary.update(
            {
                "forms_found": form_results.get("forms_found", 0),
                "form_total_scenarios": form_results.get("total_scenarios", 0),
                "form_passed_scenarios": form_results.get("passed_scenarios", 0),
                "form_failed_scenarios": form_results.get("failed_scenarios", 0),
            }
        )
    if scroll_results:
        summary["scroll_result"] = scroll_results.get("result")
    if scroll_subtype_scenarios:
        summary["scroll_subtype_probe_count"] = len(scroll_subtype_scenarios)
    return summary


class AuditStepTracker:
    """Track major audit pipeline steps and produce failure context."""

    def __init__(self) -> None:
        self._url: Optional[str] = None
        self._steps: Dict[str, Dict[str, Any]] = {}
        self._last_successful_step: Optional[str] = None
        self._current_step: Optional[str] = None

    def set_url(self, url: Optional[str]) -> None:
        self._url = url

    @property
    def url(self) -> Optional[str]:
        return self._url

    @property
    def last_successful_step(self) -> Optional[str]:
        return self._last_successful_step

    @property
    def current_step(self) -> Optional[str]:
        return self._current_step

    def begin_step(self, step: str) -> None:
        self._current_step = step
        self._steps.setdefault(
            step,
            {
                "step": step,
                "label": STEP_LABELS.get(step, step),
                "status": None,
                "started_at": _utc_now_iso(),
            },
        )

    def record_step(
        self,
        step: str,
        *,
        status: str,
        reason: Optional[str] = None,
        payload_samples: Optional[Dict[str, Any]] = None,
        evidence: Optional[Any] = None,
        url: Optional[str] = None,
    ) -> Dict[str, Any]:
        if url:
            self._url = url
        timestamp = _utc_now_iso()
        record = self._steps.get(step) or {
            "step": step,
            "label": STEP_LABELS.get(step, step),
            "started_at": timestamp,
        }
        record.update(
            {
                "status": status,
                "timestamp": timestamp,
                "url": self._url,
                "reason": reason,
                "payload_samples": trim_payload_sample(payload_samples or {}),
                "evidence": trim_payload_sample(evidence) if evidence is not None else None,
            }
        )
        if status == STATUS_SUCCESS:
            record["ended_at"] = timestamp
            self._last_successful_step = step
        elif status == STATUS_FAILURE:
            record["ended_at"] = timestamp
        self._steps[step] = record
        if self._current_step == step:
            self._current_step = None
        return dict(record)

    def build_failure_context(
        self,
        failing_step: str,
        *,
        reason: str,
        evidence: Optional[Any] = None,
    ) -> Dict[str, Any]:
        return {
            "url": self._url,
            "last_successful_step": self._last_successful_step,
            "last_successful_step_label": STEP_LABELS.get(self._last_successful_step or "", None),
            "failing_step": failing_step,
            "failing_step_label": STEP_LABELS.get(failing_step, failing_step),
            "failure_reason": reason,
            "captured_evidence": trim_payload_sample(evidence) if evidence is not None else None,
            "completed_steps": self.build_manifest(),
        }

    def build_manifest(self) -> Dict[str, Any]:
        manifest: Dict[str, Any] = {
            "url": self._url,
            "last_successful_step": self._last_successful_step,
            "steps": [],
        }
        for step in STEP_ORDER:
            record = self._steps.get(step)
            if record:
                manifest["steps"].append(dict(record))
        for step, record in self._steps.items():
            if step not in STEP_ORDER:
                manifest["steps"].append(dict(record))
        return manifest

    def format_step_message(self, record: Dict[str, Any]) -> str:
        label = record.get("label") or record.get("step") or "Step"
        status = str(record.get("status") or "unknown").upper()
        url = record.get("url") or self._url or "(unknown URL)"
        parts = [f"[{label}] {status}", f"URL: {url}"]
        if record.get("reason"):
            parts.append(f"Reason: {record['reason']}")
        return " | ".join(parts)

    def format_failure_message(self, context: Dict[str, Any]) -> str:
        last_ok = context.get("last_successful_step_label") or context.get("last_successful_step") or "none"
        failing = context.get("failing_step_label") or context.get("failing_step") or "unknown"
        reason = context.get("failure_reason") or "Unknown error"
        url = context.get("url") or self._url or "(unknown URL)"
        return (
            f"Audit flow failed at {failing} | Last successful: {last_ok} | "
            f"URL: {url} | Reason: {reason}"
        )


def resolve_audit_logger_for_original_audit(
    original_audit_id: Optional[int],
    *,
    project_id: Optional[int] = None,
):
    """Best-effort AuditLogger for heal/verify steps tied to an original audit."""
    if not original_audit_id:
        return None
    try:
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB
        from core.audit.logger import AuditLogger

        with get_db_session() as db:
            audit = db.get(AnalyticsPresenceAuditDB, original_audit_id)
            if audit is None:
                return None
            session_id = str(audit.audit_session_id or "").strip()
            if not session_id:
                return None
            pid = project_id if project_id is not None else audit.project_id
            logger = AuditLogger(session_id, pid)
            logger.current_url = getattr(audit, "url", None)
            return logger
    except Exception:
        return None


def log_page_load_step(
    audit_logger: Any,
    url: str,
    *,
    success: bool,
    reason: Optional[str] = None,
    final_url: Optional[str] = None,
    page_title: Optional[str] = None,
    challenge_detected: bool = False,
) -> None:
    audit_logger.begin_audit_step(STEP_PAGE_LOAD, url=url)
    audit_logger.log_audit_step(
        STEP_PAGE_LOAD,
        status=STATUS_SUCCESS if success else STATUS_FAILURE,
        url=url,
        reason=reason,
        payload_samples={
            "final_url": final_url or url,
            "page_title": page_title,
            "challenge_detected": challenge_detected,
        },
    )


def log_beacon_capture_step(
    audit_logger: Any,
    url: str,
    *,
    beacon_urls: Optional[List[str]] = None,
    parsed_beacons: Optional[List[Dict[str, Any]]] = None,
    ga4_hits: Optional[List[Any]] = None,
    success: Optional[bool] = None,
    reason: Optional[str] = None,
) -> None:
    from core.audit.beacon_store import build_beacon_step_payload

    payload = build_beacon_step_payload(
        beacon_urls=beacon_urls,
        parsed_beacons=parsed_beacons,
    )
    if ga4_hits:
        for hit in ga4_hits[:3]:
            if isinstance(hit, dict):
                payload.setdefault("beacon_samples", []).append(
                    str(hit.get("url") or hit.get("request_url") or hit)[:400]
                )
            else:
                payload.setdefault("beacon_samples", []).append(str(hit)[:400])
    samples = payload.get("beacon_samples") or []
    resolved_success = success if success is not None else bool(samples)
    audit_logger.begin_audit_step(STEP_BEACON_CAPTURE, url=url)
    audit_logger.log_audit_step(
        STEP_BEACON_CAPTURE,
        status=STATUS_SUCCESS if resolved_success else STATUS_FAILURE,
        url=url,
        reason=reason or (None if resolved_success else "No tracking beacons captured during audit window"),
        payload_samples=payload,
        evidence={
            "beacon_samples": samples,
            "parsed_beacons": payload.get("parsed_beacons") or [],
        },
    )


def log_interaction_detection_step(
    audit_logger: Any,
    url: str,
    *,
    cta_results=None,
    form_results=None,
    probe_scenarios=None,
    scroll_results=None,
    scroll_subtype_scenarios=None,
    search_scenarios=None,
    skipped: bool = False,
    scope_runner=None,
    reason: Optional[str] = None,
) -> None:
    summary = summarize_interaction_detection(
        cta_results=cta_results,
        form_results=form_results,
        probe_scenarios=probe_scenarios,
        scroll_results=scroll_results,
        scroll_subtype_scenarios=scroll_subtype_scenarios,
        search_scenarios=search_scenarios,
    )
    if not skipped and scope_runner is not None:
        from core.audit.interaction_scope import any_interaction_audit_enabled

        if getattr(scope_runner, "is_scoped", False) and not any_interaction_audit_enabled(
            scope_runner
        ):
            skipped = True
            reason = reason or (
                "Interaction detection not in scope — only infrastructure audits requested"
            )
    if skipped:
        status = STATUS_SKIPPED
    else:
        ran_any = any(
            [
                cta_results is not None,
                form_results is not None,
                scroll_results is not None,
                bool(scroll_subtype_scenarios),
                bool(probe_scenarios),
                bool(search_scenarios),
            ]
        )
        status = STATUS_SUCCESS if ran_any else STATUS_FAILURE
    audit_logger.begin_audit_step(STEP_INTERACTION_DETECTION, url=url)
    audit_logger.log_audit_step(
        STEP_INTERACTION_DETECTION,
        status=status,
        url=url,
        reason=reason or (None if status != STATUS_FAILURE else "No interaction probes ran for this URL"),
        payload_samples=summary,
        evidence=summary,
    )


def log_data_layer_capture_step(
    audit_logger: Any,
    url: str,
    pushes: List[Dict[str, Any]],
    *,
    reason: Optional[str] = None,
    capture_required: bool = True,
) -> None:
    samples = sample_data_layer_pushes(pushes)
    audit_logger.begin_audit_step(STEP_DATA_LAYER_CAPTURE, url=url)
    if not capture_required:
        audit_logger.log_audit_step(
            STEP_DATA_LAYER_CAPTURE,
            status=STATUS_SKIPPED,
            url=url,
            reason=(
                "Data Layer capture not required — no Define Goals metrics with "
                "datalayer_event_name are configured for this project"
            ),
            payload_samples={"push_count": len(pushes), "push_samples": samples},
        )
        return
    audit_logger.log_audit_step(
        STEP_DATA_LAYER_CAPTURE,
        status=STATUS_SUCCESS if samples else STATUS_FAILURE,
        url=url,
        reason=reason or (None if samples else "No Data Layer pushes captured"),
        payload_samples={"push_count": len(pushes), "push_samples": samples},
        evidence={"push_samples": samples},
    )


def log_validation_step(
    audit_logger: Any,
    url: str,
    *,
    health_score: int,
    total_scenarios: int,
    passed_scenarios: int,
    failed_scenarios: int,
    warning_scenarios: int,
    overall_status: str,
) -> None:
    has_findings = failed_scenarios > 0 or overall_status == "FAIL"
    audit_logger.begin_audit_step(STEP_VALIDATION, url=url)
    audit_logger.log_audit_step(
        STEP_VALIDATION,
        status=STATUS_SUCCESS,
        url=url,
        emit_level="WARNING" if has_findings else "SUCCESS",
        reason=(
            f"{failed_scenarios} scenario(s) failed validation"
            if has_findings
            else None
        ),
        payload_samples={
            "health_score": health_score,
            "overall_status": overall_status,
            "total_scenarios": total_scenarios,
            "passed_scenarios": passed_scenarios,
            "failed_scenarios": failed_scenarios,
            "warning_scenarios": warning_scenarios,
        },
    )


def log_auto_heal_step(
    audit_logger: Any,
    *,
    url: Optional[str] = None,
    success: bool,
    reason: Optional[str] = None,
    payload_samples: Optional[Dict[str, Any]] = None,
) -> None:
    if url:
        audit_logger.set_current_url(url)
    audit_logger.begin_audit_step(STEP_AUTO_HEAL, url=url)
    audit_logger.log_audit_step(
        STEP_AUTO_HEAL,
        status=STATUS_SUCCESS if success else STATUS_FAILURE,
        url=url,
        reason=reason,
        payload_samples=payload_samples,
    )


def log_verification_step(
    audit_logger: Any,
    *,
    url: Optional[str] = None,
    success: bool,
    reason: Optional[str] = None,
    payload_samples: Optional[Dict[str, Any]] = None,
    evidence: Optional[Any] = None,
) -> None:
    if url:
        audit_logger.set_current_url(url)
    audit_logger.begin_audit_step(STEP_VERIFICATION, url=url)
    audit_logger.log_audit_step(
        STEP_VERIFICATION,
        status=STATUS_SUCCESS if success else STATUS_FAILURE,
        url=url,
        reason=reason,
        payload_samples=payload_samples,
        evidence=evidence,
    )
