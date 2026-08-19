"""HTTP adapters that preserve existing Launch/AEP proof response contracts."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH
from core.proof.contracts import AttemptPolicy, ProofRequest
from core.proof.orchestrator import run_proof
from core.proof.persistence import ProofStore, mark_verifying
from core.proof.scheduler import schedule_proof


URL_ABOUT_BLANK = "about:blank"

logger = logging.getLogger(__name__)


def _resolve_launch_heal_url(
    heal_context: Dict[str, Any],
    heal_rows: List[Any],
    completion: Dict[str, Any],
) -> str:
    url = str(heal_context.get("heal_url") or "").strip()
    if url:
        return url
    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        src = str(row.get("source_url") or row.get("url") or "").strip()
        if src:
            return src
    scoped = heal_context.get("scoped_project_data")
    if isinstance(scoped, dict):
        for key in ("project_domain_url", "project_url", "project_domain", "url"):
            val = str(scoped.get(key) or "").strip()
            if val:
                return val
    return str(completion.get("heal_url") or "").strip()


def _extract_datalayer_event_name(row: Dict[str, Any]) -> str:
    direct = str(row.get("datalayer_event_name") or "").strip()
    if direct:
        return direct
    expected = row.get("expected_contract")
    if not isinstance(expected, dict):
        return ""
    for key in ("datalayer_event_name", "event_name", "event", "name"):
        value = str(expected.get(key) or "").strip()
        if value:
            return value
    observed = row.get("observed_contract")
    if isinstance(observed, dict):
        for key in ("datalayer_event_name", "event_name", "event"):
            value = str(observed.get(key) or "").strip()
            if value:
                return value
    return ""


def _extract_event_id(row: Dict[str, Any]) -> Any:
    """Pull Adobe Analytics event id from the heal row or its contracts."""
    direct = row.get("event_id")
    if direct is not None and str(direct).strip():
        return direct
    for contract_key in ("expected_contract", "observed_contract"):
        contract = row.get(contract_key)
        if not isinstance(contract, dict):
            continue
        for key in ("event_id", "eventId", "aa_event_id"):
            value = contract.get(key)
            if value is not None and str(value).strip():
                return value
    return None


def _storage_key_for_heal_row(
    row: Dict[str, Any],
    *,
    index: int,
    row_keys: List[str],
) -> str:
    for field in ("row_key", "storage_key"):
        value = str(row.get(field) or "").strip()
        if value:
            return value
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    if scenario_id:
        for key in row_keys:
            parts = str(key).split("::")
            segment = parts[-2].strip().lower() if len(parts) >= 3 else ""
            if segment and segment == scenario_id:
                return str(key).strip()
    if index < len(row_keys):
        return str(row_keys[index] or "").strip()
    return ""


def _enrich_proof_row_trigger_mode(row: Dict[str, Any]) -> Dict[str, Any]:
    """Stamp trigger_mode on proof rows when the heal row omitted it."""
    if str(row.get("trigger_mode") or "").strip():
        return row
    try:
        from core.heal.launch.core.contract_bridge import read_contract_with_row_identity
        from core.heal.launch.core.launch_rule_scope import HEAL_CORRELATION_FIELD
        from core.heal.launch.core.trigger_mode import decide_trigger_mode

        contract = read_contract_with_row_identity(row)
        if contract is None:
            return row
        element = row.get("element_context") if isinstance(row.get("element_context"), dict) else {}
        decision = decide_trigger_mode(row, contract, element)
        enriched = dict(row)
        enriched["trigger_mode"] = decision.get("trigger_mode")
        enriched["trigger_mode_reason"] = decision.get("trigger_mode_reason")
        if (
            str(decision.get("trigger_mode") or "").strip().lower() == "inject"
            and not enriched.get("heal_correlation_field")
        ):
            enriched["heal_correlation_field"] = HEAL_CORRELATION_FIELD
        return enriched
    except Exception:
        return row


def _launch_proof_rows(
    heal_rows: List[Any],
    *,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    from core.heal.launch.core.runtime_proof import enrich_heal_rows_source_urls

    keys = [str(key or "").strip() for key in (row_keys or []) if str(key or "").strip()]
    enriched = enrich_heal_rows_source_urls(
        [dict(row) for row in heal_rows if isinstance(row, dict)],
        row_keys=keys,
        heal_url=heal_url,
    )
    rows: List[Dict[str, Any]] = []
    for index, row in enumerate(enriched):
        storage_key = _storage_key_for_heal_row(row, index=index, row_keys=keys)
        proof_row = _enrich_proof_row_trigger_mode(
            {
                "row_key": storage_key or None,
                "storage_key": storage_key or None,
                "scenario_id": row.get("scenario_id"),
                "interaction_filter_key": row.get("interaction_filter_key"),
                "gap_code": row.get("gap_code"),
                "source_url": row.get("source_url") or row.get("url"),
                "expected_contract": row.get("expected_contract"),
                "observed_contract": row.get("observed_contract"),
                "element_context": row.get("element_context"),
                "element_metadata": row.get("element_metadata"),
                "discovery_id": row.get("discovery_id"),
                "contract_provenance": row.get("contract_provenance"),
                "datalayer_event_name": _extract_datalayer_event_name(row),
                "event_id": _extract_event_id(row),
                "trigger_mode": row.get("trigger_mode"),
                "trigger_mode_reason": row.get("trigger_mode_reason"),
                "heal_correlation_field": row.get("heal_correlation_field"),
                "proof_driver_key": row.get("proof_driver_key"),
                "proof_wait_ms": row.get("proof_wait_ms"),
            }
        )
        proof_row = _apply_launch_proof_row_defaults(proof_row, source_row=row)
        rows.append(proof_row)
    return rows


def _stamp_proof_driver_metadata(
    proof_row: Dict[str, Any],
    *,
    source_row: Dict[str, Any],
) -> Dict[str, Any]:
    """Ensure proof_driver_key and proof_wait_ms are present for deferred runs."""
    enriched = dict(proof_row)
    merged = {**source_row, **enriched}
    try:
        from core.heal.launch.core.proof_drivers.registry import get_proof_driver_key_for_row
        from core.heal.launch.core.proof_runner_bridge import proof_wait_ms_for_row

        # Always resolve via helper so auth rows override a stale Form stamp.
        enriched["proof_driver_key"] = get_proof_driver_key_for_row(merged)
        if enriched.get("proof_wait_ms") is None:
            enriched["proof_wait_ms"] = proof_wait_ms_for_row(merged)
    except Exception:  # noqa: BLE001
        logger.debug("failed to stamp proof driver metadata", exc_info=True)
        if enriched.get("proof_wait_ms") is None:
            enriched["proof_wait_ms"] = 500
    return enriched


def _apply_listen_no_correlation(
    proof_row: Dict[str, Any],
    *,
    reason: str,
) -> Dict[str, Any]:
    enriched = dict(proof_row)
    enriched["require_correlation"] = False
    if not str(enriched.get("trigger_mode") or "").strip():
        enriched["trigger_mode"] = "listen"
        enriched["trigger_mode_reason"] = enriched.get("trigger_mode_reason") or reason
    if (
        enriched.get("heal_correlation_field")
        and str(enriched.get("trigger_mode") or "").strip().lower() == "listen"
    ):
        enriched.pop("heal_correlation_field", None)
    return enriched


def _apply_launch_proof_row_defaults(
    proof_row: Dict[str, Any],
    *,
    source_row: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Scenario-class proof defaults for deferred Launch verification.

    - adobe_page_view → audit-style (RSID + PageName), listen, no correlation
    - other infrastructure → listen, no correlation (avoid legacy-rule false fails)
    - interaction listen → no correlation
    - interaction inject → keep correlation gate (unchanged)
    """
    enriched = _stamp_proof_driver_metadata(proof_row, source_row=source_row)
    scenario = str(enriched.get("scenario_id") or source_row.get("scenario_id") or "").strip().lower()
    mode = str(enriched.get("trigger_mode") or "").strip().lower()
    evidence_mode = str(enriched.get("proof_evidence_mode") or "").strip().lower()

    if scenario == "adobe_page_view" or evidence_mode == "page_view_audit":
        enriched["proof_evidence_mode"] = "page_view_audit"
        return _apply_listen_no_correlation(
            enriched, reason="adobe_page_view_tag_presence"
        )

    try:
        from core.audit.infrastructure_scenarios import is_infrastructure_scenario_id

        if is_infrastructure_scenario_id(scenario):
            return _apply_listen_no_correlation(
                enriched, reason="infrastructure_listen_proof"
            )
    except Exception:  # noqa: BLE001
        logger.debug("infrastructure scenario check failed", exc_info=True)

    if mode == "listen":
        return _apply_listen_no_correlation(enriched, reason="interaction_listen_proof")

    return enriched


def _apply_adobe_page_view_proof_defaults(
    proof_row: Dict[str, Any],
    *,
    source_row: Dict[str, Any],
) -> Dict[str, Any]:
    """Backward-compatible alias for page-view audit defaults."""
    return _apply_launch_proof_row_defaults(proof_row, source_row=source_row)


def build_launch_proof_request(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    heal_rows: List[Any],
    completion: Dict[str, Any],
    library_build_skipped: bool = False,
    rollback_on_fail: bool = False,
) -> ProofRequest:
    """Assemble a canonical ``ProofRequest`` for Launch deferred proof."""
    heal_url = _resolve_launch_heal_url(heal_context, heal_rows, completion)
    row_keys = [
        str(key or "").strip()
        for key in (heal_context.get("row_keys") or [])
        if str(key or "").strip()
    ]
    proof_rows = _launch_proof_rows(heal_rows, row_keys=row_keys, heal_url=heal_url)
    if not row_keys:
        row_keys = [
            str(row.get("row_key") or row.get("storage_key") or "")
            for row in proof_rows
            if str(row.get("row_key") or row.get("storage_key") or "").strip()
        ]
    correlation_id = str(
        completion.get("correlation_id")
        or heal_context.get("correlation_id")
        or ""
    ).strip() or None
    scoped = heal_context.get("scoped_project_data")
    expected_contract: Dict[str, Any] = {
        "rows": proof_rows,
        "project_data": scoped if isinstance(scoped, dict) else {},
        "heal_rows": list(heal_rows or []),
        "row_keys": row_keys,
        "correlation_id": correlation_id,
        "library_build_skipped": bool(library_build_skipped),
    }
    return ProofRequest(
        implementation_id=str(implementation_id),
        config_id=int(config_id),
        project_id=int(project_id),
        platform=PLATFORM_LAUNCH,
        heal_url=heal_url,
        expected_contract=expected_contract,
        row_keys=row_keys,
        scenario_ids=list(heal_context.get("scenario_ids") or []),
        correlation_id=correlation_id,
        publish_environment=heal_context.get("publish_environment"),
        rollback_on_fail=bool(rollback_on_fail),
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=3, retry_delay_s=2.0),
    )


def maybe_schedule_deferred_launch_proof(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    heal_rows: List[Any],
    completion: Dict[str, Any],
    library_build_skipped: bool = False,
    background_tasks: Any = None,
) -> Optional[str]:
    """Schedule deferred Launch proof when policy allows; returns job id or None."""
    from core.heal.launch.proof_policy import launch_deferred_proof_enabled
    from env_defaults import env_heal_proof_rollback_on_fail

    proof_requested = bool(
        heal_context.get("proof_requested") or heal_context.get("auto_verify")
    )
    if not launch_deferred_proof_enabled(proof_requested=proof_requested):
        return None

    request = build_launch_proof_request(
        implementation_id=implementation_id,
        config_id=config_id,
        project_id=project_id,
        heal_context=heal_context,
        heal_rows=heal_rows,
        completion=completion,
        library_build_skipped=library_build_skipped,
        rollback_on_fail=env_heal_proof_rollback_on_fail(),
    )
    if not request.heal_url:
        logger.warning(
            "Deferred Launch proof skipped — missing heal_url (implementation_id=%s)",
            implementation_id,
        )
        return None

    request.validate()
    mark_verifying(request)
    job_id = schedule_proof(request, background_tasks=background_tasks)
    logger.info(
        "Deferred Launch proof scheduled job=%s implementation_id=%s",
        job_id,
        implementation_id,
    )
    return job_id


def build_aep_proof_request(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
    project_details: Optional[Dict[str, Any]] = None,
    rollback_on_fail: bool = False,
) -> ProofRequest:
    """Assemble a canonical ``ProofRequest`` for AEP deferred proof."""
    from core.heal.aep.heal_url import resolve_aep_heal_url

    heal_url = resolve_aep_heal_url(
        heal_context,
        project_details,
        completion=completion,
    )
    expected_contract = dict(completion) if completion else {}
    expected_contract.setdefault("flow", "aep_websdk_heal")
    if heal_url and not expected_contract.get("heal_url"):
        expected_contract["heal_url"] = heal_url
    heal_plan = expected_contract.get("heal_plan")
    scenario_ids: List[str] = list(heal_context.get("scenario_ids") or [])
    if isinstance(heal_plan, dict) and heal_plan.get("scenario_ids"):
        scenario_ids = list(heal_plan.get("scenario_ids") or scenario_ids)
    row_keys = list(heal_context.get("row_keys") or [])
    correlation_id = str(
        completion.get("correlation_id")
        or heal_context.get("correlation_id")
        or ""
    ).strip() or None

    return ProofRequest(
        implementation_id=str(implementation_id),
        config_id=int(config_id),
        project_id=int(project_id),
        platform=PLATFORM_AEP_WEBSDK,
        heal_url=heal_url or URL_ABOUT_BLANK,
        expected_contract=expected_contract,
        row_keys=row_keys,
        scenario_ids=scenario_ids,
        correlation_id=correlation_id,
        publish_environment=heal_context.get("publish_environment"),
        rollback_on_fail=bool(rollback_on_fail),
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=3, retry_delay_s=2.0),
    )


def maybe_schedule_deferred_aep_proof(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
    project_details: Optional[Dict[str, Any]] = None,
    background_tasks: Any = None,
) -> Optional[str]:
    """Schedule deferred AEP proof when policy allows; returns job id or None."""
    from core.heal.aep.proof_policy import aep_deferred_proof_enabled
    from env_defaults import env_heal_proof_rollback_on_fail

    proof_requested = bool(
        heal_context.get("proof_requested") or heal_context.get("auto_verify")
    )
    if not aep_deferred_proof_enabled(proof_requested=proof_requested):
        return None

    request = build_aep_proof_request(
        implementation_id=implementation_id,
        config_id=config_id,
        project_id=project_id,
        heal_context=heal_context,
        completion=completion,
        project_details=project_details,
        rollback_on_fail=env_heal_proof_rollback_on_fail(),
    )
    if not request.heal_url or request.heal_url == URL_ABOUT_BLANK:
        logger.warning(
            "Deferred AEP proof skipped — missing heal_url (implementation_id=%s)",
            implementation_id,
        )
        return None

    request.validate()
    mark_verifying(request)
    job_id = schedule_proof(request, background_tasks=background_tasks)
    logger.info(
        "Deferred AEP proof scheduled job=%s implementation_id=%s",
        job_id,
        implementation_id,
    )
    return job_id


def _gtm_expected_events(heal_context: Dict[str, Any], completion: Dict[str, Any]) -> List[str]:
    """Events the post-heal proof should require.

    Prefer heal-row contracts only. The deploy manifest's ``event_names`` lists the
    *entire* Define Goals catalog (including clicks/forms). A passive page collect
    cannot fire those, so treating the full catalog as expected always fails
    verification after a successful Auto Heal.
    """
    _ = completion  # reserved for future manifest fallbacks (intentionally unused)
    names: List[str] = []
    seen: set = set()

    def add(raw: Any) -> None:
        text = str(raw or "").strip()
        if not text:
            return
        key = text.lower()
        if key in seen:
            return
        seen.add(key)
        names.append(text)

    for row in heal_context.get("heal_rows") or []:
        if not isinstance(row, dict):
            continue
        contract = row.get("expected_contract")
        if isinstance(contract, dict):
            add(contract.get("datalayer_event_name") or contract.get("event_name"))
        add(row.get("datalayer_event_name") or row.get("event_name"))

    # No row-level names → empty list keeps proof presence-based (GTM loaded).
    # Do not fall back to the full manifest catalog.
    return names


def build_gtm_proof_request(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
    scoped_project_data: Optional[Dict[str, Any]] = None,
    rollback_on_fail: bool = False,
) -> ProofRequest:
    """Assemble a canonical ``ProofRequest`` for GTM deferred proof."""
    from core.heal.gtm.heal_url import resolve_gtm_heal_url

    heal_url = resolve_gtm_heal_url(
        heal_context,
        scoped_project_data,
        completion=completion,
    )
    deploy_manifest = completion.get("deploy_manifest") or completion.get("manifest") or {}
    expected_events = _gtm_expected_events(heal_context, completion)
    expected_contract: Dict[str, Any] = {
        "flow": "gtm_heal",
        "heal_context": dict(heal_context),
        "heal_rows": list(heal_context.get("heal_rows") or []),
        "row_keys": list(heal_context.get("row_keys") or []),
        "deploy_manifest": deploy_manifest if isinstance(deploy_manifest, dict) else {},
        "manifest": deploy_manifest if isinstance(deploy_manifest, dict) else {},
        "expected_events": expected_events,
        "heal_url": heal_url,
    }
    if isinstance(scoped_project_data, dict):
        expected_contract["scoped_project_data"] = scoped_project_data

    return ProofRequest(
        implementation_id=str(implementation_id),
        config_id=int(config_id),
        project_id=int(project_id),
        platform=PLATFORM_GTM,
        heal_url=heal_url or URL_ABOUT_BLANK,
        expected_contract=expected_contract,
        row_keys=list(heal_context.get("row_keys") or []),
        scenario_ids=list(heal_context.get("scenario_ids") or []),
        publish_environment=heal_context.get("publish_environment"),
        rollback_on_fail=bool(rollback_on_fail),
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=3, retry_delay_s=2.0),
    )


def maybe_schedule_deferred_gtm_proof(
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
    scoped_project_data: Optional[Dict[str, Any]] = None,
    background_tasks: Any = None,
) -> Optional[str]:
    """Schedule deferred GTM proof when policy allows; returns job id or None."""
    from core.heal.gtm.proof_policy import gtm_deferred_proof_enabled
    from env_defaults import env_heal_proof_rollback_on_fail

    proof_requested = bool(
        heal_context.get("proof_requested") or heal_context.get("auto_verify")
    )
    if not gtm_deferred_proof_enabled(proof_requested=proof_requested):
        return None

    request = build_gtm_proof_request(
        implementation_id=implementation_id,
        config_id=config_id,
        project_id=project_id,
        heal_context=heal_context,
        completion=completion,
        scoped_project_data=scoped_project_data,
        rollback_on_fail=env_heal_proof_rollback_on_fail(),
    )
    if not request.heal_url or request.heal_url == URL_ABOUT_BLANK:
        logger.warning(
            "Deferred GTM proof skipped — missing heal_url (implementation_id=%s)",
            implementation_id,
        )
        return None

    request.validate()
    mark_verifying(request)
    job_id = schedule_proof(request, background_tasks=background_tasks)
    logger.info(
        "Deferred GTM proof scheduled job=%s implementation_id=%s",
        job_id,
        implementation_id,
    )
    return job_id


def _implementation_id_from_completion(completion: Dict[str, Any], config_id: int) -> str:
    for key in ("implementation_id", "impl_id"):
        value = str(completion.get(key) or "").strip()
        if value:
            return value
    heal_plan = completion.get("heal_plan") if isinstance(completion.get("heal_plan"), dict) else {}
    value = str(heal_plan.get("implementation_id") or "").strip()
    if value:
        return value
    return f"aep_proof_config_{config_id}"


async def run_aep_runtime_proof_via_canonical(
    *,
    config_id: int,
    project_id: int,
    completion: Dict[str, Any],
    persist: bool = True,
    store: Optional[ProofStore] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Route ``/aep/heal-runtime-proof`` through the canonical orchestrator.

    Returns the driver payload (existing response shape) with additive
    ``verification_status`` when available.
    """
    heal_url = str(completion.get("heal_url") or "").strip()
    request = ProofRequest(
        implementation_id=_implementation_id_from_completion(completion, config_id),
        config_id=config_id,
        project_id=project_id,
        platform=PLATFORM_AEP_WEBSDK,
        heal_url=heal_url or URL_ABOUT_BLANK,
        expected_contract=dict(completion),
        correlation_id=completion.get("correlation_id"),
        row_keys=list(completion.get("row_keys") or []),
        scenario_ids=list(
            (completion.get("heal_plan") or {}).get("scenario_ids")
            if isinstance(completion.get("heal_plan"), dict)
            else []
        ),
        persist=persist,
        rollback_on_fail=False,
        attempt_policy=AttemptPolicy(max_attempts=1),
        force_refresh=force_refresh,
    )
    # heal_url is required; if missing, driver returns unverifiable — still valid.
    if not heal_url:
        # Satisfy validate() with a placeholder; driver handles empty URL.
        request.heal_url = URL_ABOUT_BLANK
    result = await run_proof(request, store=store)
    payload = dict(result.driver_result)
    payload["verification_status"] = result.verification_status
    payload["idempotent_replay"] = result.idempotent_replay
    return payload


def _gtm_implementation_id(
    completion: Dict[str, Any],
    heal_context: Dict[str, Any],
    config_id: int,
) -> str:
    for source in (completion, heal_context):
        value = str(source.get("implementation_id") or "").strip()
        if value:
            return value
    return f"gtm_proof_config_{config_id}"


async def run_gtm_runtime_proof_via_canonical(
    *,
    config_id: int,
    project_id: int,
    heal_context: Dict[str, Any],
    completion: Dict[str, Any],
    persist: bool = True,
    store: Optional[ProofStore] = None,
) -> Dict[str, Any]:
    """Route ``/gtm/heal-runtime-proof`` through the canonical orchestrator.

    Mirrors ``run_aep_runtime_proof_via_canonical``: interactive post-heal verify
    (single attempt, no auto-rollback). Returns the GTM driver payload plus
    ``verification_status``.
    """
    impl_id = _gtm_implementation_id(completion, heal_context, config_id)
    request = build_gtm_proof_request(
        implementation_id=impl_id,
        config_id=config_id,
        project_id=project_id,
        heal_context=heal_context,
        completion=completion,
        scoped_project_data=(
            heal_context.get("scoped_project_data")
            if isinstance(heal_context.get("scoped_project_data"), dict)
            else None
        ),
        rollback_on_fail=False,
    )
    request.persist = persist
    # Interactive UI verify — a couple attempts with short delay so GTM CDN
    # publish can catch up (AEP uses 1; GTM container lag is slower).
    request.attempt_policy = AttemptPolicy(max_attempts=2, retry_delay_s=3.0)
    if not request.heal_url or request.heal_url == URL_ABOUT_BLANK:
        request.heal_url = URL_ABOUT_BLANK
    result = await run_proof(request, store=store)
    payload = dict(result.driver_result) if isinstance(result.driver_result, dict) else {}
    payload["verification_status"] = result.verification_status
    payload["idempotent_replay"] = result.idempotent_replay
    evidence = payload.get("evidence") if isinstance(payload.get("evidence"), dict) else {}
    # Shape a nested ``proof`` block so the UI can mirror the AEP mapper.
    payload.setdefault(
        "proof",
        {
            "all_pass": str(payload.get("status") or "").lower() in {"passed", "pass"},
            "url": payload.get("url") or request.heal_url,
            "evidence": evidence,
            "expected_events": list(evidence.get("expected_events") or []),
            "missing_expected_events": list(evidence.get("missing_expected_events") or []),
            "observed_events": list(evidence.get("observed_events") or []),
        },
    )
    return payload


async def run_adobe_runtime_proof_via_canonical(
    *,
    project_data: Any,
    heal_rows: List[Any],
    library_build_skipped: bool = False,
    row_keys: Optional[List[str]] = None,
    heal_url: Optional[str] = None,
    project_id: Optional[int] = None,
    original_audit_id: Optional[int] = None,
    config_id: Optional[int] = None,
    implementation_id: Optional[str] = None,
    persist: bool = False,
    store: Optional[ProofStore] = None,
) -> Dict[str, Any]:
    """Route ``/adobe/heal/runtime-proof`` through existing Launch proof + normalize.

    Keeps the legacy ``{skipped, row_results, ...}`` response fields. When
    ``config_id`` + ``implementation_id`` are supplied and ``persist`` is True,
    also records VERIFYING → terminal status via the shared store.
    """
    from core.heal.launch.core.runtime_proof import run_heal_runtime_proof
    from core.proof.contracts import normalize_driver_proof
    from core.proof.persistence import mark_verifying, persist_proof_result
    from core.proof.contracts import ProofResult

    url = str(heal_url or "").strip()
    can_persist = bool(persist and config_id and implementation_id and project_id)

    request: Optional[ProofRequest] = None
    if can_persist:
        request = ProofRequest(
            implementation_id=str(implementation_id),
            config_id=int(config_id),
            project_id=int(project_id),
            platform=PLATFORM_LAUNCH,
            heal_url=url or URL_ABOUT_BLANK,
            expected_contract={
                "project_data": project_data,
                "heal_rows": list(heal_rows or []),
                "row_keys": list(row_keys or []),
            },
            row_keys=list(row_keys or []),
            persist=True,
            rollback_on_fail=False,
            attempt_policy=AttemptPolicy(max_attempts=1),
        )
        mark_verifying(request, store=store)

    legacy = await run_heal_runtime_proof(
        project_data,
        list(heal_rows or []),
        library_build_skipped=bool(library_build_skipped),
        row_keys=list(row_keys or []),
        heal_url=heal_url,
        project_id=project_id,
        original_audit_id=original_audit_id,
    )

    # Map legacy row_results into a driver-like status for normalization.
    row_results = legacy.get("row_results") if isinstance(legacy, dict) else {}
    if legacy.get("skipped"):
        driver_like = {"status": "skipped", "reason": legacy.get("reason"), **legacy}
    elif isinstance(row_results, dict) and row_results:
        failed = sum(
            1
            for row in row_results.values()
            if isinstance(row, dict)
            and str(row.get("verification_status") or row.get("proof_status") or "").lower()
            == "failed"
        )
        verified = sum(
            1
            for row in row_results.values()
            if isinstance(row, dict)
            and str(row.get("verification_status") or row.get("proof_status") or "").lower()
            == "verified"
        )
        if failed:
            status = "failed"
        elif verified:
            status = "passed"
        else:
            status = "unverifiable"
        driver_like = {"status": status, **legacy}
    else:
        driver_like = {"status": "unverifiable", **(legacy if isinstance(legacy, dict) else {})}

    verification_status = normalize_driver_proof(driver_like)
    if isinstance(legacy, dict):
        legacy = {**legacy, "verification_status": verification_status}

    if request is not None:
        result = ProofResult(
            verification_status=verification_status,
            driver_result=driver_like if isinstance(driver_like, dict) else {},
            platform=PLATFORM_LAUNCH,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
            evidence={"legacy_runtime_proof": True},
        )
        persist_proof_result(request, result, store=store)

    return legacy if isinstance(legacy, dict) else {"result": legacy}
