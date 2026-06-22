"""
PRD weighted health scoring shared by audit persistence and heal impact.

Single entry point for _calculate_weighted_score so audit saves and heal deltas
use the same business-criticality formula.
"""
from __future__ import annotations

from typing import Any, Dict, List


def calculate_weighted_health_score(
    scenario_results: List[Dict[str, Any]],
) -> Dict[str, Any]:
    from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine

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
    }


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

    scenarios = scenarios_dicts_from_db_rows(scenario_rows)
    weighted = calculate_weighted_health_score(scenarios)
    counts = count_scenario_statuses(scenarios)
    health_score = int(weighted.get("health_score", 0))
    category_breakdown = weighted.get("category_scores") or {}

    evidence_summary["category_scores"] = category_scores_to_percentage_map(
        category_breakdown
    )
    technical_details["category_breakdown"] = category_breakdown

    if str(overall_status).upper() != "CANCELLED":
        overall_status = overall_status_from_weighted_score(health_score)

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
