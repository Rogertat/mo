"""Map CDP slice inventory/scenarios into the coverage interaction ledger (Phase 5)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.audit.coverage.ledger import CoverageLedger
from core.interaction.cdp.inventory import build_cdp_inventory_id

logger = logging.getLogger(__name__)


def record_slice_interactions(
    ledger: CoverageLedger,
    *,
    page_url: str,
    inventory: Optional[List[Dict[str, Any]]] = None,
    scenarios: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """Record discovered + terminal interaction dispositions from one page slice."""
    count = 0
    for item in inventory or []:
        if not isinstance(item, dict):
            continue
        interaction_id = str(item.get("discovery_id") or "").strip()
        filter_key = str(item.get("interaction_filter_key") or "").strip().lower()
        if not interaction_id:
            interaction_id = build_cdp_inventory_id(
                page_url=page_url,
                interaction_filter_key=filter_key,
                control=item.get("element") if isinstance(item.get("element"), dict) else None,
            )
        meta = item.get("element_metadata") if isinstance(item.get("element_metadata"), dict) else {}
        safety = str(
            meta.get("safety_decision")
            or item.get("safety_classification")
            or ""
        ).strip().lower()
        eligible = safety not in {"block"}
        ledger.record_interaction_discovered(
            interaction_id,
            interaction_filter_key=filter_key or "unknown",
            safety_classification=safety or None,
            eligible=eligible,
            page_url=page_url,
        )
        if safety == "block":
            reason = str(meta.get("safety_reason") or "safety_policy_blocked")
            try:
                ledger.record_interaction_result(
                    interaction_id,
                    state="policy_excluded",
                    reason=reason,
                    attempted=False,
                    observed=False,
                )
            except Exception:
                pass
        count += 1

    for scenario in scenarios or []:
        if not isinstance(scenario, dict):
            continue
        filter_key = str(scenario.get("interaction_filter_key") or "").strip().lower()
        meta = scenario.get("metadata") if isinstance(scenario.get("metadata"), dict) else {}
        control = {
            "selector": str(meta.get("selector") or ""),
            "text": str(meta.get("control_label") or scenario.get("title") or ""),
            "href": str(meta.get("href") or ""),
        }
        interaction_id = build_cdp_inventory_id(
            page_url=page_url,
            interaction_filter_key=filter_key,
            control=control,
        )
        safety = str(meta.get("safety_decision") or "").strip().lower()
        if interaction_id not in ledger.snapshot().interactions:
            ledger.record_interaction_discovered(
                interaction_id,
                interaction_filter_key=filter_key or "unknown",
                safety_classification=safety or None,
                eligible=safety != "block",
                page_url=page_url,
            )
            count += 1

        status = str(scenario.get("status") or "").strip().upper()
        window = scenario.get("evidence_window") if isinstance(scenario.get("evidence_window"), dict) else {}
        beacon_ids = list(window.get("correlated_beacon_ids") or [])
        details = str(scenario.get("details") or "")

        if safety == "block" or "Skipped by CDP safety policy" in details:
            reason = str(meta.get("safety_reason") or details or "safety_policy_blocked")
            ledger.record_interaction_result(
                interaction_id,
                state="policy_excluded",
                reason=reason[:255],
                attempted=False,
                observed=False,
                correlated_beacon_ids=beacon_ids,
            )
        elif status == "PASS":
            ledger.record_interaction_result(
                interaction_id,
                state="observed",
                reason="",
                attempted=True,
                observed=True,
                correlated_beacon_ids=beacon_ids,
            )
        elif status == "FAIL":
            ledger.record_interaction_result(
                interaction_id,
                state="failed",
                reason=(details or "interaction_failed")[:255],
                attempted=True,
                observed=False,
                correlated_beacon_ids=beacon_ids,
            )
        elif status == "INFO" and "safety" in details.lower():
            ledger.record_interaction_result(
                interaction_id,
                state="policy_excluded",
                reason=(details or "safety_policy_blocked")[:255],
                attempted=False,
                observed=False,
                correlated_beacon_ids=beacon_ids,
            )
        elif status in {"INFO", "WARN"}:
            # Soft outcomes: attempted but not conclusively observed.
            ledger.record_interaction_result(
                interaction_id,
                state="skipped",
                reason=(details or "soft_outcome")[:255],
                attempted=True,
                observed=bool(window.get("matched")),
                correlated_beacon_ids=beacon_ids,
            )
    return count


def persist_slice_interactions_to_db(
    *,
    audit_id: int,
    audit_session_id: str,
    page_url: str,
    inventory: Optional[List[Dict[str, Any]]] = None,
    scenarios: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """Convenience: ledger + DB persistence for one page collection."""
    from core.audit.coverage.ledger_repository import LedgerRepository
    from database import get_db_session

    ledger = CoverageLedger(scan_type="deep_scan")
    count = record_slice_interactions(
        ledger,
        page_url=page_url,
        inventory=inventory,
        scenarios=scenarios,
    )
    if count <= 0:
        return 0
    repo = LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
    try:
        with get_db_session() as db:
            repo.sync_from_ledger(db, ledger)
    except Exception as exc:
        logger.warning("Failed to persist slice interactions for %s: %s", page_url, exc)
    return count
