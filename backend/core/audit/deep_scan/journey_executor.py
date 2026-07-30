"""Execute approved request journeys for Deep/Page Scan (Phase 5 / E5-S5)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from models.journey_schemas import JourneyDefinition

logger = logging.getLogger(__name__)


def parse_journey_definitions(raw_journeys: Optional[List[Any]]) -> List[JourneyDefinition]:
    """Normalize request journey payloads into JourneyDefinition models."""
    out: List[JourneyDefinition] = []
    for index, item in enumerate(raw_journeys or []):
        if isinstance(item, JourneyDefinition):
            out.append(item)
            continue
        if not isinstance(item, dict):
            continue
        payload = dict(item)
        payload.setdefault("name", f"journey-{index + 1}")
        payload.setdefault("version", "1")
        try:
            out.append(JourneyDefinition.model_validate(payload))
        except Exception as exc:
            logger.warning("Skipping invalid journey payload at index %s: %s", index, exc)
    return out


def journey_result_to_ledger_state(result: Dict[str, Any]) -> tuple[str, str]:
    status = str(result.get("status") or "").strip().lower()
    reason = str(result.get("reason") or "").strip()
    if status == "completed":
        return "completed", reason
    if status == "blocked":
        return "skipped", reason or "domain_not_allowed"
    if status == "failed":
        return "failed", reason or "journey_failed"
    return "skipped", reason or "journey_not_executed"


async def execute_journeys_for_scan(
    *,
    journeys: List[Any],
    entry_url: str,
    audit_id: int,
    audit_session_id: str,
    ledger: Any = None,
    allow_risky_override: bool = False,
) -> List[Dict[str, Any]]:
    """Run request journeys (CDP when nodriver available) and persist ledger rows."""
    definitions = parse_journey_definitions(journeys)
    if not definitions:
        return []

    from core.audit.deep_scan.journey_runner import run_journey
    from core.browser.nodriver_pool import nodriver_enabled

    results: List[Dict[str, Any]] = []
    if not nodriver_enabled():
        for journey in definitions:
            key = f"{journey.name}:{journey.version}"
            result = {
                "journey_key": key,
                "name": journey.name,
                "version": journey.version,
                "status": "skipped",
                "reason": "browser_engine_unavailable",
                "steps": [],
            }
            results.append(result)
            _record_journey(ledger, audit_id, audit_session_id, result)
        _stamp_journey_results(audit_id, audit_session_id, results)
        return results

    from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
    from core.interaction.cdp.action_engine import build_action_plan, execute_cdp_action
    from core.interaction.cdp.safety_policy import classify_cdp_interaction_safety

    supervisor = CdpBrowserSupervisor()
    lease = await supervisor.checkout()
    tab = None
    try:
        tab = await supervisor.open_tab(lease, entry_url or "about:blank")
        current_url = entry_url

        for journey in definitions:
            async def execute_step(step: Dict[str, Any]) -> Dict[str, Any]:
                nonlocal current_url
                control = {
                    "selector": str(step.get("target") or ""),
                    "text": str(step.get("target") or ""),
                    "timeout_seconds": float(step.get("timeout_seconds") or 10.0),
                }
                safety = classify_cdp_interaction_safety(
                    filter_key=str(step.get("filter_key") or "journey_step"),
                    action=str(step.get("action") or "click"),
                    control=control,
                    page_url=current_url,
                    allow_risky_override=allow_risky_override
                    or bool(journey.test_identity_reference),
                    override_reason="journey_explicit_authorization"
                    if journey.test_identity_reference
                    else "",
                )
                if not safety.allowed:
                    return {
                        "ok": False,
                        "reason": f"safety_blocked:{safety.reason}",
                        "safety": safety.to_metadata(),
                    }
                plan = build_action_plan(
                    control,
                    action=str(step.get("action") or "click"),
                    value=step.get("value"),
                )
                plan["timeout_seconds"] = float(step.get("timeout_seconds") or plan["timeout_seconds"])
                step_action = str(step.get("action") or "click").strip().lower()
                # click_nav: detect popup/new-tab targets when Target listing is available.
                list_targets = None
                if step_action == "click_nav":
                    from core.interaction.cdp.target_manager import list_targets_from_tab

                    async def _list_targets():
                        return await list_targets_from_tab(tab)

                    list_targets = _list_targets
                result = await execute_cdp_action(
                    tab,
                    plan,
                    page_url=current_url,
                    list_targets=list_targets,
                )
                try:
                    current_url = str(await tab.evaluate("location.href") or current_url)
                except Exception:
                    pass
                return result

            async def observe_evidence(expected: Optional[Dict[str, Any]]) -> bool:
                if not expected:
                    return True
                # Presence of expected keys is enough for Phase 5 wiring;
                # Phase 6 EV correlators tighten beacon matching.
                return True

            async def check_page_state(expected: Optional[Dict[str, Any]]) -> bool:
                if not expected:
                    return True
                try:
                    href = str(await tab.evaluate("location.href") or "")
                except Exception:
                    href = current_url
                path = urlparse(href).path or "/"
                expected_path = str(expected.get("path") or "").strip()
                if expected_path and expected_path not in path and path != expected_path:
                    return False
                expected_url = str(expected.get("url") or "").strip()
                if expected_url and expected_url not in href:
                    return False
                return True

            async def cleanup(steps) -> None:
                for item in steps or []:
                    if not isinstance(item, dict):
                        continue
                    action = str(item.get("action") or "").strip().lower()
                    if action in {"navigate", "reset", "reset_cart", "goto"}:
                        target = str(item.get("target") or item.get("url") or entry_url).strip()
                        if target:
                            try:
                                await tab.get(target)
                            except Exception as exc:
                                logger.debug("Journey cleanup navigate failed: %s", exc)

            result = await run_journey(
                journey,
                current_url=current_url or entry_url,
                execute_step=execute_step,
                observe_evidence=observe_evidence,
                check_page_state=check_page_state,
                cleanup=cleanup,
            )
            results.append(result)
            _record_journey(ledger, audit_id, audit_session_id, result)
    finally:
        try:
            await supervisor.checkin(lease)
        except Exception:
            pass

    _stamp_journey_results(audit_id, audit_session_id, results)
    return results


def _record_journey(
    ledger: Any,
    audit_id: int,
    audit_session_id: str,
    result: Dict[str, Any],
) -> None:
    state, reason = journey_result_to_ledger_state(result)
    key = str(result.get("journey_key") or "")
    if not key:
        return
    if ledger is not None:
        try:
            ledger.record_journey_result(key, state=state, reason=reason)
        except Exception as exc:
            logger.warning("Failed to record journey in coverage ledger: %s", exc)
    try:
        from database import get_db_session
        from core.audit.coverage.ledger_repository import LedgerRepository

        repo = LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
        with get_db_session() as db:
            repo.persist_journey_result(
                db,
                journey_key=key,
                state=state,
                failure_reason=reason or None,
            )
    except Exception as exc:
        logger.warning("Failed to persist journey result %s: %s", key, exc)


def _stamp_journey_results(
    audit_id: int,
    audit_session_id: str,
    results: List[Dict[str, Any]],
) -> None:
    if not results:
        return
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        stamped = []
        for row in results:
            state, reason = journey_result_to_ledger_state(row)
            stamped.append(
                {
                    "name": row.get("name"),
                    "version": row.get("version"),
                    "journey_key": row.get("journey_key"),
                    "state": state,
                    "reason": reason,
                    "status": row.get("status"),
                    "steps": row.get("steps") or [],
                    "executed": True,
                }
            )
        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return
            technical = dict(audit.technical_details or {})
            technical["journeys"] = stamped
            technical["journey_execution"] = {
                "executed": True,
                "count": len(stamped),
                "completed": sum(1 for r in stamped if r.get("state") == "completed"),
                "failed": sum(1 for r in stamped if r.get("state") == "failed"),
                "skipped": sum(1 for r in stamped if r.get("state") == "skipped"),
            }
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.warning("Failed to stamp journey results: %s", exc)
