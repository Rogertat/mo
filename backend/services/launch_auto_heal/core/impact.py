"""
Compute heal score impact by patching the original audit scenario set.

Verification audits supply per-row status evidence only; this module recalculates
weighted health scores on the original population before and after verified patches.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from services.audit_scenario_status_consistency import effective_scenario_status
from services.audit_weighted_scoring import (
    calculate_weighted_health_score,
    category_scores_to_percentage_map,
)

_SCENARIO_PATCH_FIELDS = (
    ("after_details", "details"),
    ("after_evidence", "evidence"),
    ("after_recommendation", "recommendation"),
    ("after_ui_details", "ui_details"),
)


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()


def scenario_matches_row(
    scenario: Dict[str, Any],
    scenario_id: str,
    source_url: str,
) -> bool:
    if _normalize(scenario.get("scenario_id")) != _normalize(scenario_id):
        return False
    scenario_url = _normalize(scenario.get("source_url"))
    target_url = _normalize(source_url)
    if not scenario_url or not target_url:
        return True
    return scenario_url == target_url


def _merge_verified_row_into_scenario(
    scenario: Dict[str, Any],
    row: Dict[str, Any],
) -> Dict[str, Any]:
    scenario_id = str(row.get("scenario_id") or scenario.get("scenario_id") or "")
    details = row.get("after_details")
    if details is None:
        details = scenario.get("details")
    evidence = row.get("after_evidence")
    if evidence is None:
        evidence = scenario.get("evidence")

    after_status = effective_scenario_status(
        scenario_id,
        str(row.get("after_status") or "").strip(),
        details=details,
        evidence=evidence,
    )
    if not after_status:
        return scenario

    merged = {**scenario, "status": after_status}
    for src_key, dest_key in _SCENARIO_PATCH_FIELDS:
        if src_key in row and row.get(src_key) is not None:
            merged[dest_key] = row.get(src_key)
    return merged


def patch_scenarios_for_heal(
    original_scenarios: List[Dict[str, Any]],
    row_results: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    patched = copy.deepcopy(original_scenarios)
    for row in row_results:
        if _normalize(row.get("verification_status")) != "verified":
            continue
        after_status = str(row.get("after_status") or "").strip()
        if not after_status:
            continue
        scenario_id = str(row.get("scenario_id") or "")
        source_url = str(row.get("source_url") or row.get("url") or "")
        for index, scenario in enumerate(patched):
            if scenario_matches_row(scenario, scenario_id, source_url):
                patched[index] = _merge_verified_row_into_scenario(scenario, row)
    return patched


def compute_heal_impact(
    original_scenarios: List[Dict[str, Any]],
    row_results: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not original_scenarios:
        return None

    before = calculate_weighted_health_score(original_scenarios)
    patched = patch_scenarios_for_heal(original_scenarios, row_results)
    after = calculate_weighted_health_score(patched)

    before_health = int(before.get("health_score", 0))
    after_health = int(after.get("health_score", 0))

    return {
        "before_health_score": before_health,
        "after_health_score": after_health,
        "score_delta": after_health - before_health,
        "before_category_scores": category_scores_to_percentage_map(
            before.get("category_scores") or {}
        ),
        "after_category_scores": category_scores_to_percentage_map(
            after.get("category_scores") or {}
        ),
        "category_breakdown_before": before.get("category_scores") or {},
        "category_breakdown_after": after.get("category_scores") or {},
        "scenario_count": len(original_scenarios),
    }


def apply_heal_impact_to_audit(
    db: Any,
    audit_id: int,
    row_results: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Patch verified scenario rows on the original audit and persist weighted scores.

    Updates analytics_presence_scenarios statuses, analytics_presence_audits health_score,
    evidence_summary.category_scores, and technical_details.category_breakdown + heal_impact.
    """
    from sqlmodel import select

    from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
    from services.audit_weighted_scoring import (
        overall_status_from_weighted_score,
        scenario_dict_from_db_row,
        count_scenario_statuses,
    )

    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if not audit:
        return None

    scenario_rows = list(
        db.exec(
            select(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.audit_id == audit_id
            )
        ).all()
    )
    if not scenario_rows:
        return None

    original_scenarios = [scenario_dict_from_db_row(row) for row in scenario_rows]
    impact = compute_heal_impact(original_scenarios, row_results)
    if not impact:
        return None

    patched = patch_scenarios_for_heal(original_scenarios, row_results)
    for db_row, patched_scenario in zip(scenario_rows, patched):
        changed = False
        next_status = str(patched_scenario.get("status") or "").strip()
        if next_status and db_row.status != next_status:
            db_row.status = next_status
            changed = True
        for field in ("details", "recommendation", "ui_details"):
            next_value = patched_scenario.get(field)
            if next_value is not None and getattr(db_row, field) != next_value:
                setattr(db_row, field, next_value)
                changed = True
        next_evidence = patched_scenario.get("evidence")
        if next_evidence is not None and db_row.evidence != next_evidence:
            db_row.evidence = next_evidence
            changed = True
        if changed:
            db.add(db_row)

    counts = count_scenario_statuses(patched)
    audit.health_score = int(impact["after_health_score"])
    audit.total_scenarios = counts["total"]
    audit.passed_scenarios = counts["passed"]
    audit.failed_scenarios = counts["failed"]
    audit.warning_scenarios = counts["warning"]
    if audit.overall_status != "CANCELLED":
        audit.overall_status = overall_status_from_weighted_score(
            int(impact["after_health_score"])
        )

    evidence_summary = dict(audit.evidence_summary or {})
    evidence_summary["category_scores"] = impact.get("after_category_scores") or {}
    evidence_summary["heal_impact"] = {
        "before_health_score": impact.get("before_health_score"),
        "after_health_score": impact.get("after_health_score"),
        "score_delta": impact.get("score_delta"),
        "before_category_scores": impact.get("before_category_scores") or {},
        "after_category_scores": impact.get("after_category_scores") or {},
        "scenario_count": impact.get("scenario_count"),
    }
    audit.evidence_summary = evidence_summary

    technical_details = dict(audit.technical_details or {})
    technical_details["category_breakdown"] = impact.get("category_breakdown_after") or {}
    technical_details["heal_impact"] = dict(evidence_summary["heal_impact"])
    audit.technical_details = technical_details

    db.add(audit)
    return impact
