"""Unified manual and scheduled heal re-check via canonical proof (Release 6).

When a deploy request's linked config carries heal proof context and policy allows,
re-check runs ``run_proof_sync`` (interaction proof). Otherwise the caller falls back
to the legacy credential-free presence scan (``evaluate_recheck``).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlmodel import Session

from core.deploy.recheck import ERROR, FAILED, PASSED, RecheckVerdict
from core.heal.verification_status import PROOF_FAILED, PROOF_INCONCLUSIVE, VERIFIED
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)
from core.proof.contracts import ProofRequest, ProofResult
from core.proof.recheck_policy import heal_recheck_proof_enabled
from env_defaults import env_heal_proof_rollback_on_fail
from models import AutotagConfigureDB, DeployRequestDB, DeployRequestRecheckDB, ProjectDB

logger = logging.getLogger(__name__)

RECHECK_METHOD_PRESENCE = "presence_scan"
RECHECK_METHOD_PROOF = "interaction_proof"

_FLOW_TO_PLATFORM = {
    "aep_websdk_heal": PLATFORM_AEP_WEBSDK,
    "adobe_launch_heal": PLATFORM_LAUNCH,
    "gtm_heal": PLATFORM_GTM,
}

ProofRunner = Callable[[ProofRequest], ProofResult]


def _any_recheck_proof_flag_enabled() -> bool:
    """Fast gate — skip DB reads when every re-check proof switch is OFF."""
    from env_defaults import (
        env_aep_heal_proof_enabled,
        env_aep_heal_recheck_enabled,
        env_gtm_heal_proof_enabled,
        env_heal_proof_enabled,
        env_heal_recheck_proof_enabled,
        env_launch_heal_proof_enabled,
    )

    if env_aep_heal_recheck_enabled():
        return True
    if not env_heal_recheck_proof_enabled():
        return False
    if not env_heal_proof_enabled():
        return False
    return (
        env_launch_heal_proof_enabled()
        or env_gtm_heal_proof_enabled()
        or env_aep_heal_proof_enabled()
    )


@dataclass
class HealRecheckContext:
    platform: str
    config_id: int
    project_id: int
    implementation_id: str
    completion: Dict[str, Any] = field(default_factory=dict)
    heal_context: Dict[str, Any] = field(default_factory=dict)
    heal_rows: List[Any] = field(default_factory=list)
    heal_url: str = ""
    library_build_skipped: bool = False
    project_details: Optional[Dict[str, Any]] = None


def _coerce_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return dict(parsed) if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}


def _platform_from_flow(flow: str) -> Optional[str]:
    return _FLOW_TO_PLATFORM.get(str(flow or "").strip().lower())


def _platform_from_deployment_type(deployment_type: Optional[str]) -> Optional[str]:
    raw = str(deployment_type or "").strip().lower()
    if raw in {"aep", "aep_websdk"}:
        return PLATFORM_AEP_WEBSDK
    if raw == "gtm":
        return PLATFORM_GTM
    if raw in {"adobe", "adobe_launch", "launch"}:
        return PLATFORM_LAUNCH
    return normalize_platform_id(raw) if raw else None


def _extract_heal_rows(completion: Dict[str, Any], heal_context: Dict[str, Any]) -> List[Any]:
    rows = list(heal_context.get("heal_rows") or [])
    if rows:
        return rows
    rows = list(completion.get("heal_rows") or [])
    if rows:
        return rows
    heal_plan = completion.get("heal_plan")
    if isinstance(heal_plan, dict):
        fixes = heal_plan.get("fixes")
        if isinstance(fixes, list) and fixes:
            return fixes
    return []


def has_heal_proof_contract(context: HealRecheckContext) -> bool:
    """True when the config carries enough row contract to run interaction proof."""
    if context.heal_rows:
        return True
    row_keys = list(context.heal_context.get("row_keys") or [])
    if row_keys:
        return True
    heal_plan = context.completion.get("heal_plan")
    if isinstance(heal_plan, dict):
        fixes = heal_plan.get("fixes")
        if isinstance(fixes, list) and fixes:
            return True
    manifest = context.completion.get("deploy_manifest") or context.completion.get("manifest") or {}
    if isinstance(manifest, dict):
        if manifest.get("event_names") or manifest.get("heal_context"):
            return True
        verification = manifest.get("verification")
        if isinstance(verification, dict) and verification.get("row_results"):
            return True
    return False


def load_heal_recheck_context(db: Session, req: DeployRequestDB) -> Optional[HealRecheckContext]:
    """Load heal proof context for a deploy request, if any."""
    config_id = int(getattr(req, "config_id", 0) or 0)
    if not config_id:
        return None

    config = db.get(AutotagConfigureDB, config_id)
    if not config:
        return None

    completion = _coerce_dict(config.completion_details)
    flow = str(completion.get("flow") or "").strip().lower()
    platform = _platform_from_flow(flow) or _platform_from_deployment_type(req.deployment_type)
    if not platform:
        return None

    heal_context = _coerce_dict(completion.get("heal_context"))
    payload = _coerce_dict(req.payload)
    if payload:
        for key in ("heal_context", "row_keys", "scenario_ids", "categories", "heal_url"):
            if key in payload and payload[key] is not None:
                if key == "heal_context" and isinstance(payload[key], dict):
                    heal_context = {**heal_context, **payload[key]}
                elif key not in heal_context or not heal_context.get(key):
                    heal_context[key] = payload[key]
        if payload.get("heal_rows") and not heal_context.get("heal_rows"):
            heal_context["heal_rows"] = payload["heal_rows"]

    if platform == PLATFORM_GTM:
        try:
            impl_results = (
                json.loads(config.implementation_results)
                if config.implementation_results
                else {}
            )
        except (json.JSONDecodeError, TypeError):
            impl_results = {}
        results = impl_results.get("results") if isinstance(impl_results, dict) else {}
        if isinstance(results, dict):
            deploy_manifest = results.get("deploy_manifest")
            if isinstance(deploy_manifest, dict):
                completion.setdefault("deploy_manifest", deploy_manifest)
                completion.setdefault("manifest", deploy_manifest)
                manifest_ctx = deploy_manifest.get("heal_context")
                if isinstance(manifest_ctx, dict):
                    heal_context = {**manifest_ctx, **heal_context}

    heal_rows = _extract_heal_rows(completion, heal_context)
    implementation_id = str(
        req.implementation_id
        or completion.get("implementation_id")
        or config.implementation_id
        or ""
    ).strip()
    if not implementation_id:
        return None

    heal_url = ""
    if platform == PLATFORM_AEP_WEBSDK:
        from core.heal.aep.heal_url import resolve_aep_heal_url

        project = db.get(ProjectDB, req.project_id)
        project_details = None
        if project:
            project_details = {
                "project_domain_url": getattr(project, "project_domain_url", None),
            }
        heal_url = resolve_aep_heal_url(heal_context, project_details, completion=completion)
    elif platform == PLATFORM_GTM:
        from core.heal.gtm.heal_url import resolve_gtm_heal_url

        heal_url = resolve_gtm_heal_url(
            heal_context,
            heal_context.get("scoped_project_data"),
            completion=completion,
        )
    elif platform == PLATFORM_LAUNCH:
        from core.proof.adapters import _resolve_launch_heal_url

        heal_url = _resolve_launch_heal_url(heal_context, heal_rows, completion)

    if not heal_url:
        heal_url = str(
            heal_context.get("heal_url")
            or completion.get("heal_url")
            or payload.get("heal_url")
            or ""
        ).strip()

    if not flow and not has_heal_proof_contract(
        HealRecheckContext(
            platform=platform,
            config_id=config_id,
            project_id=req.project_id,
            implementation_id=implementation_id,
            completion=completion,
            heal_context=heal_context,
            heal_rows=heal_rows,
            heal_url=heal_url,
        )
    ):
        return None

    project = db.get(ProjectDB, req.project_id)
    project_details = None
    if project:
        project_details = {"project_domain_url": getattr(project, "project_domain_url", None)}

    return HealRecheckContext(
        platform=platform,
        config_id=config_id,
        project_id=req.project_id,
        implementation_id=implementation_id,
        completion=completion,
        heal_context=heal_context,
        heal_rows=heal_rows,
        heal_url=heal_url,
        library_build_skipped=bool(completion.get("library_build_skipped")),
        project_details=project_details,
    )


def build_recheck_proof_request(
    context: HealRecheckContext,
    *,
    source: str,
) -> ProofRequest:
    """Build a canonical proof request for re-check (always force-refresh)."""
    from core.proof.adapters import (
        build_aep_proof_request,
        build_gtm_proof_request,
        build_launch_proof_request,
    )

    rollback = env_heal_proof_rollback_on_fail()
    common = dict(
        implementation_id=context.implementation_id,
        config_id=context.config_id,
        project_id=context.project_id,
        heal_context=context.heal_context,
        rollback_on_fail=rollback,
    )

    if context.platform == PLATFORM_LAUNCH:
        request = build_launch_proof_request(
            **common,
            heal_rows=context.heal_rows,
            completion=context.completion,
            library_build_skipped=context.library_build_skipped,
        )
    elif context.platform == PLATFORM_AEP_WEBSDK:
        request = build_aep_proof_request(
            **common,
            completion=context.completion,
            project_details=context.project_details,
        )
    elif context.platform == PLATFORM_GTM:
        request = build_gtm_proof_request(
            **common,
            completion=context.completion,
            scoped_project_data=context.heal_context.get("scoped_project_data"),
        )
    else:
        raise ValueError(f"Unsupported platform for re-check proof: {context.platform}")

    request.force_refresh = True
    request.recheck_source = source
    if not request.heal_url or request.heal_url == "about:blank":
        if context.heal_url:
            request.heal_url = context.heal_url
    return request


def detect_regression(*, prior_status: Optional[str], new_status: str) -> bool:
    prior = str(prior_status or "").strip().upper()
    new = str(new_status or "").strip().upper()
    return prior == VERIFIED and new == PROOF_FAILED


def proof_result_to_recheck_verdict(
    result: ProofResult,
    *,
    platform: str,
    prior_verification_status: Optional[str] = None,
) -> RecheckVerdict:
    """Map a canonical proof result onto the deploy re-check row shape."""
    status = result.verification_status
    regression = detect_regression(
        prior_status=prior_verification_status,
        new_status=status,
    )
    detected: Dict[str, Any] = {
        "recheck_method": RECHECK_METHOD_PROOF,
        "platform": platform,
        "verification_status": status,
        "regression_detected": regression,
        "heal_url": result.heal_url,
        "idempotent_replay": bool(result.idempotent_replay),
        "rolled_back": bool(result.rolled_back),
        "proof": result.driver_result,
    }
    if status == VERIFIED:
        recheck_status = PASSED
        summary = f"{platform} interaction proof passed on {result.heal_url or 'target page'}."
        detected["last_verified_at"] = datetime.now(timezone.utc).isoformat()
    elif status == PROOF_FAILED:
        recheck_status = FAILED
        summary = f"{platform} interaction proof failed — healed event may no longer fire."
        if regression:
            summary = (
                f"Regression detected: {platform} interaction proof failed after prior verification."
            )
    elif status == PROOF_INCONCLUSIVE:
        recheck_status = ERROR
        summary = f"{platform} interaction proof inconclusive (consent, bot block, or unreadable)."
    else:
        recheck_status = ERROR
        summary = f"{platform} interaction proof returned unexpected status: {status}."

    return RecheckVerdict(
        status=recheck_status,
        expected_signal=platform,
        detected=detected,
        summary=summary,
    )


def presence_recheck_verdict(
    deployment_type: Optional[str],
    scan_results: Optional[Dict[str, Any]],
    *,
    scan_error: Optional[str] = None,
) -> RecheckVerdict:
    """Wrap legacy presence scan with an explicit method label."""
    from core.deploy.recheck import evaluate_recheck

    verdict = evaluate_recheck(deployment_type, scan_results, scan_error=scan_error)
    detected = dict(verdict.detected or {})
    detected["recheck_method"] = RECHECK_METHOD_PRESENCE
    detected["verification_status"] = None
    detected["regression_detected"] = False
    if verdict.status == PASSED:
        detected["presence_label"] = "Platform tag detected (presence-only re-check)"
    return RecheckVerdict(
        status=verdict.status,
        expected_signal=verdict.expected_signal,
        detected=detected,
        summary=(
            f"[Presence-only] {verdict.summary}"
            if verdict.summary and not verdict.summary.startswith("[Presence-only]")
            else verdict.summary
        ),
    )


def _default_proof_runner(request: ProofRequest) -> ProofResult:
    from core.proof.orchestrator import run_proof_sync

    return run_proof_sync(request)


def try_heal_proof_recheck(
    db: Session,
    req: DeployRequestDB,
    *,
    source: str = "manual_recheck",
    proof_runner: Optional[ProofRunner] = None,
) -> Optional[DeployRequestRecheckDB]:
    """Run interaction proof re-check when context + policy allow; else None (fallback)."""
    if not _any_recheck_proof_flag_enabled():
        return None
    context = load_heal_recheck_context(db, req)
    if context is None:
        return None
    if not has_heal_proof_contract(context):
        return None
    if not heal_recheck_proof_enabled(platform=context.platform):
        return None

    url = context.heal_url
    if not url:
        project = db.get(ProjectDB, req.project_id)
        url = str(getattr(project, "project_domain_url", "") or "").strip() if project else ""
    if not url:
        return None

    prior_status = None
    config = db.get(AutotagConfigureDB, context.config_id)
    if config:
        cd = _coerce_dict(config.completion_details)
        prior_status = str(cd.get("verification_status") or "").strip() or None
        proof = cd.get("proof")
        if isinstance(proof, dict) and proof.get("verification_status"):
            prior_status = str(proof.get("verification_status"))

    recheck = DeployRequestRecheckDB(
        deploy_request_id=req.id,
        project_id=req.project_id,
        implementation_id=req.implementation_id,
        deployment_type=req.deployment_type,
        url=url,
        status="running",
    )
    db.add(recheck)
    db.commit()
    db.refresh(recheck)
    recheck.scan_session_id = f"recheck_proof_{recheck.id}"

    proof_error: Optional[str] = None
    proof_result: Optional[ProofResult] = None
    try:
        request = build_recheck_proof_request(context, source=source)
        request.validate()
        runner = proof_runner or _default_proof_runner
        proof_result = runner(request)
    except Exception as exc:  # noqa: BLE001 - record as error verdict
        proof_error = str(exc)
        logger.warning(
            "Heal proof re-check failed for request %s: %s", req.id, exc, exc_info=True
        )

    if proof_result is not None:
        verdict = proof_result_to_recheck_verdict(
            proof_result,
            platform=context.platform,
            prior_verification_status=prior_status,
        )
    else:
        verdict = RecheckVerdict(
            status=ERROR,
            expected_signal=context.platform,
            detected={
                "recheck_method": RECHECK_METHOD_PROOF,
                "platform": context.platform,
                "verification_status": PROOF_INCONCLUSIVE,
                "regression_detected": False,
                "proof_error": proof_error,
            },
            summary=f"Interaction proof re-check could not run: {proof_error}",
        )

    recheck.status = verdict.status
    recheck.expected_signal = verdict.expected_signal
    recheck.detected = verdict.detected
    recheck.summary = (verdict.summary or "")[:1000]
    recheck.completed_at = datetime.now(timezone.utc)
    db.add(recheck)
    db.commit()
    db.refresh(recheck)
    return recheck


__all__ = [
    "HealRecheckContext",
    "RECHECK_METHOD_PRESENCE",
    "RECHECK_METHOD_PROOF",
    "build_recheck_proof_request",
    "detect_regression",
    "has_heal_proof_contract",
    "load_heal_recheck_context",
    "presence_recheck_verdict",
    "proof_result_to_recheck_verdict",
    "try_heal_proof_recheck",
]
