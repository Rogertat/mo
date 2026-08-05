"""
PRD weighted health scoring shared by audit persistence and heal impact.

Single entry point for _calculate_weighted_score so audit saves and heal deltas
use the same business-criticality formula.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def audit_interaction_scope(audit: Any) -> Optional[List[str]]:
    """Return normalized interaction_scope from audit row or technical_details."""
    scope = getattr(audit, "interaction_scope", None)
    if isinstance(scope, list) and scope:
        normalized = [str(key).strip() for key in scope if str(key).strip()]
        if normalized:
            return normalized

    technical_details = getattr(audit, "technical_details", None) or {}
    if isinstance(technical_details, dict):
        td_scope = technical_details.get("interaction_scope")
        if isinstance(td_scope, list) and td_scope:
            normalized = [str(key).strip() for key in td_scope if str(key).strip()]
            if normalized:
                return normalized
    return None


def filter_db_scenario_rows_for_interaction_scope(
    scenario_rows: List[Any],
    interaction_scope: List[str],
    session=None,
) -> List[Any]:
    """Keep only persisted scenario rows that match the audit interaction scope."""
    from core.audit.interaction_filter_service import get_audit_interaction_filters

    allowed = set(interaction_scope)
    filters = get_audit_interaction_filters(session)
    filtered: List[Any] = []
    for row in scenario_rows:
        key = str(getattr(row, "interaction_filter_key", "") or "").strip()
        if not key:
            element_metadata = getattr(row, "element_metadata", None)
            if not isinstance(element_metadata, dict):
                element_metadata = {}
            resolved = filters.resolve_filter_key(
                scenario_id=str(getattr(row, "scenario_id", "") or ""),
                element_metadata=element_metadata,
            )
            key = str(resolved or "").strip()
        if key and key in allowed:
            filtered.append(row)
    return filtered


def calculate_weighted_health_score(
    scenario_results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Shared PRD weighted health for GTM, Launch, and AEP page/deep finish paths.

    INFO / not-on-page rows are excluded from numerator and denominator (score-neutral).
    GTM uses ``GtmAuditEngine`` → Launch ``_calculate_weighted_score``; AEP engine audits
    use ``_calculate_aep_weighted_score`` with the same INFO rule; CDP finish uses this
    helper + ``calculate_layered_validation_scores`` for all three platforms.
    """
    from core.audit.engines.launch import AdvancedAnalyticsAuditEngine

    engine = AdvancedAnalyticsAuditEngine(None)
    return engine._calculate_weighted_score(scenario_results)


def scenario_dict_from_db_row(row: Any) -> Dict[str, Any]:
    return {
        "scenario_id": row.scenario_id,
        "scenario_title": row.scenario_title,
        "status": row.status,
        "source_url": row.source_url or "",
        "details": getattr(row, "details", None),
        "evidence": getattr(row, "evidence", None),
        "recommendation": getattr(row, "recommendation", None),
        "ui_details": getattr(row, "ui_details", None),
    }


def scenarios_dicts_from_db_rows(rows: List[Any]) -> List[Dict[str, Any]]:
    return [scenario_dict_from_db_row(row) for row in rows]


def category_scores_to_percentage_map(
    category_scores: Dict[str, Any],
) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for name, value in (category_scores or {}).items():
        if not isinstance(value, dict):
            continue
        pct = value.get("score_percentage")
        if pct is not None:
            out[name] = int(round(float(pct)))
    return out


def overall_status_from_weighted_score(health_score: int) -> str:
    if health_score >= 90:
        return "COMPLETED"
    if health_score >= 75:
        return "COMPLETED"
    if health_score >= 60:
        return "WARN"
    if health_score >= 40:
        return "WARN"
    return "FAIL"


def count_scenario_statuses(
    scenarios: List[Dict[str, Any]],
) -> Dict[str, int]:
    return {
        "total": len(scenarios),
        "passed": sum(1 for s in scenarios if s.get("status") == "PASS"),
        "failed": sum(
            1 for s in scenarios if s.get("status") in ("FAIL", "ORPHAN")
        ),
        "warning": sum(1 for s in scenarios if s.get("status") == "WARN"),
        "info": sum(1 for s in scenarios if s.get("status") == "INFO"),
    }


def _is_page_load_scenario(scenario: Dict[str, Any]) -> bool:
    key = str(scenario.get("interaction_filter_key") or "").strip().lower()
    if key == "page_load":
        return True
    sid = str(scenario.get("scenario_id") or "").strip().lower()
    title = str(scenario.get("scenario_title") or "").strip().lower()
    return "page_load" in sid or "page view" in title or "pageview" in title.replace(" ", "")


def calculate_layered_validation_scores(
    scenarios: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Presence / Accuracy / Coverage scores (0–100) separate from weighted health.

    INFO / not-on-page rows are never treated as bugs and are excluded from every
    layer (presence, accuracy, coverage) and from the combined page_score.

    - Presence: page-load / install proof among applicable page_load rows (PASS rate).
      Falls back to any PASS among applicable rows if no page_load rows exist.
    - Accuracy: among executed rows (PASS/WARN/FAIL/ORPHAN), weighted points
      PASS=1, WARN=0.5, FAIL/ORPHAN=0.
    - Coverage: among applicable (non-INFO) rows, share that were executed.
      Because INFO is excluded, this is 100 whenever anything was on-page/executed.
    - Overall page score: 0.2*presence + 0.5*accuracy + 0.3*coverage.
    """
    rows = [s for s in (scenarios or []) if isinstance(s, dict)]
    if not rows:
        return {
            "presence_score": 0,
            "accuracy_score": 0,
            "coverage_score": 0,
            "page_score": 0,
            "executed": 0,
            "not_applicable": 0,
            "passed": 0,
            "failed": 0,
            "warning": 0,
        }

    def _status(s: Dict[str, Any]) -> str:
        return str(s.get("status") or "").upper()

    na_rows = [s for s in rows if _status(s) == "INFO"]
    applicable = [s for s in rows if _status(s) != "INFO"]
    executed = [
        s
        for s in applicable
        if _status(s) in {"PASS", "WARN", "FAIL", "ORPHAN"}
    ]

    page_load_rows = [
        s for s in applicable if _is_page_load_scenario(s)
    ]
    if page_load_rows:
        presence_pass = sum(1 for s in page_load_rows if _status(s) == "PASS")
        presence_score = int(round(100.0 * presence_pass / len(page_load_rows)))
    elif applicable:
        any_pass = any(_status(s) == "PASS" for s in applicable)
        presence_score = 100 if any_pass else 0
    else:
        # Only INFO / not-on-page rows — neutral, not a presence failure.
        presence_score = 100

    points = 0.0
    for s in executed:
        status = _status(s)
        if status == "PASS":
            points += 1.0
        elif status == "WARN":
            points += 0.5
    accuracy_score = int(round(100.0 * points / len(executed))) if executed else (
        100 if not applicable else 0
    )
    # Applicable-only: INFO must not reduce coverage.
    coverage_score = (
        int(round(100.0 * len(executed) / len(applicable))) if applicable else 100
    )
    page_score = int(
        round(0.2 * presence_score + 0.5 * accuracy_score + 0.3 * coverage_score)
    )
    return {
        "presence_score": presence_score,
        "accuracy_score": accuracy_score,
        "coverage_score": coverage_score,
        "page_score": page_score,
        "executed": len(executed),
        "not_applicable": len(na_rows),
        "passed": sum(1 for s in executed if _status(s) == "PASS"),
        "failed": sum(
            1 for s in executed if _status(s) in {"FAIL", "ORPHAN"}
        ),
        "warning": sum(1 for s in executed if _status(s) == "WARN"),
    }


def is_audit_run_in_progress(audit: Any) -> bool:
    """True while a multi-URL audit is still running and only partial rows are persisted."""
    overall = str(getattr(audit, "overall_status", "") or "").upper().replace("-", "_")
    if overall in {"RUNNING", "IN_PROGRESS"}:
        return True

    evidence_summary = getattr(audit, "evidence_summary", None) or {}
    technical_details = getattr(audit, "technical_details", None) or {}
    if isinstance(evidence_summary, dict) and evidence_summary.get("live_partial"):
        return True
    if isinstance(technical_details, dict) and technical_details.get("live_partial"):
        return True
    return False


def _tag_scan_score_from_audit(audit: Any) -> Optional[Dict[str, Any]]:
    """Derive Tag Scan health from persisted mapping when scenario rows are absent."""
    evidence_summary = getattr(audit, "evidence_summary", None) or {}
    technical_details = getattr(audit, "technical_details", None) or {}
    scan_type = ""
    if isinstance(evidence_summary, dict):
        scan_type = str(evidence_summary.get("scan_type") or "").strip().lower()
    if not scan_type and isinstance(technical_details, dict):
        scan_type = str(technical_details.get("scan_type") or "").strip().lower()
    if scan_type != "tag_scan" or not isinstance(technical_details, dict):
        return None

    tag_scan = technical_details.get("tag_scan")
    if not isinstance(tag_scan, dict):
        return None
    mapping_raw = tag_scan.get("mapping")
    if not isinstance(mapping_raw, dict):
        return None

    try:
        from core.audit.tag_scan.schemas import XdrMappingResult
        from core.audit.tag_scan.xdr_mapper import calculate_tag_scan_health_score

        mapping = XdrMappingResult.model_validate(mapping_raw)
    except Exception:
        return None

    return calculate_tag_scan_health_score(mapping)


def build_weighted_audit_snapshot(
    audit: Any,
    scenario_rows: List[Any],
) -> Dict[str, Any]:
    """
    Derive display-ready weighted scores from persisted scenario rows.

    Ensures API responses reflect PRD weighted scoring even when the stored
    audit.health_score predates weighted persistence.
    """
    evidence_summary = dict(getattr(audit, "evidence_summary", None) or {})
    technical_details = dict(getattr(audit, "technical_details", None) or {})
    overall_status = getattr(audit, "overall_status", "UNKNOWN")

    if not scenario_rows:
        tag_score = _tag_scan_score_from_audit(audit)
        if tag_score is not None:
            health_score = int(tag_score.get("health_score", 0) or 0)
            evidence_summary["coverage_rate"] = health_score
            evidence_summary["data_quality"] = health_score
            category_scores = tag_score.get("category_scores") or {}
            if isinstance(category_scores, dict) and category_scores:
                evidence_summary["category_scores"] = category_scores
            else:
                evidence_summary.setdefault(
                    "category_scores",
                    {"Tag Presence Audit": health_score},
                )
            category_breakdown = tag_score.get("category_breakdown")
            if isinstance(category_breakdown, dict) and category_breakdown:
                technical_details["category_breakdown"] = category_breakdown
            if str(overall_status).upper() != "CANCELLED":
                overall_status = overall_status_from_weighted_score(health_score)
            return {
                "health_score": health_score,
                "overall_status": overall_status,
                "evidence_summary": evidence_summary,
                "technical_details": technical_details,
                "total_scenarios": int(tag_score.get("total_scenarios", 0) or 0),
                "passed_scenarios": int(tag_score.get("passed_scenarios", 0) or 0),
                "failed_scenarios": int(tag_score.get("failed_scenarios", 0) or 0),
                "warning_scenarios": int(tag_score.get("warning_scenarios", 0) or 0),
            }
        return {
            "health_score": int(getattr(audit, "health_score", 0) or 0),
            "overall_status": overall_status,
            "evidence_summary": evidence_summary,
            "technical_details": technical_details,
            "total_scenarios": int(getattr(audit, "total_scenarios", 0) or 0),
            "passed_scenarios": int(getattr(audit, "passed_scenarios", 0) or 0),
            "failed_scenarios": int(getattr(audit, "failed_scenarios", 0) or 0),
            "warning_scenarios": int(getattr(audit, "warning_scenarios", 0) or 0),
        }

    interaction_scope = audit_interaction_scope(audit)
    if interaction_scope:
        scenario_rows = filter_db_scenario_rows_for_interaction_scope(
            scenario_rows,
            interaction_scope,
        )

    scenarios = scenarios_dicts_from_db_rows(scenario_rows)
    weighted = calculate_weighted_health_score(scenarios)
    counts = count_scenario_statuses(scenarios)
    health_score = int(weighted.get("health_score", 0))
    category_breakdown = weighted.get("category_scores") or {}

    evidence_summary["category_scores"] = category_scores_to_percentage_map(
        category_breakdown
    )
    technical_details["category_breakdown"] = category_breakdown

    run_in_progress = is_audit_run_in_progress(audit)
    if str(overall_status).upper() != "CANCELLED" and not run_in_progress:
        overall_status = overall_status_from_weighted_score(health_score)
    elif run_in_progress:
        overall_status = "RUNNING"

    return {
        "health_score": health_score,
        "overall_status": overall_status,
        "evidence_summary": evidence_summary,
        "technical_details": technical_details,
        "total_scenarios": counts["total"],
        "passed_scenarios": counts["passed"],
        "failed_scenarios": counts["failed"],
        "warning_scenarios": counts["warning"],
    }
