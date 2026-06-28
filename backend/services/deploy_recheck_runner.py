"""Shared post-deploy re-check execution (WBS 3.3/3.6).

Extracted from the ``/recheck`` route so BOTH the route and the scheduled
re-check (3.6) run the exact same path: resolve the deployed URL, run the
injected credential-free scanner, evaluate the verdict (``deploy_recheck.
evaluate_recheck``), and persist a ``deploy_request_rechecks`` row. DB-bound but
framework-free (no FastAPI), so the scheduler can call it directly.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from sqlmodel import Session

from models import DeployRequestDB, DeployRequestRecheckDB, ProjectDB
from services.deploy_recheck import RUNNING, evaluate_recheck

# scan_runner(url, scan_session_id) -> result dict
ScanRunner = Callable[[str, Optional[str]], Dict[str, Any]]


class NoDeployUrlError(Exception):
    """Raised when the request's project has no deployed URL to re-check."""


def resolve_recheck_url(db: Session, req: DeployRequestDB) -> str:
    project = db.get(ProjectDB, req.project_id)
    url = str(getattr(project, "project_domain_url", "") or "").strip() if project else ""
    if not url:
        raise NoDeployUrlError("The project has no deployed URL to re-check")
    return url


def run_recheck_for_request(
    db: Session,
    req: DeployRequestDB,
    *,
    scan_runner: ScanRunner,
) -> DeployRequestRecheckDB:
    """Run one credential-free re-check for a request and persist the linked row.

    Raises NoDeployUrlError if the project has no URL (caller decides: 400 or skip).
    """
    url = resolve_recheck_url(db, req)

    recheck = DeployRequestRecheckDB(
        deploy_request_id=req.id,
        project_id=req.project_id,
        implementation_id=req.implementation_id,
        deployment_type=req.deployment_type,
        url=url,
        status=RUNNING,
    )
    db.add(recheck)
    db.commit()
    db.refresh(recheck)
    recheck.scan_session_id = f"recheck_{recheck.id}"

    scan_error: Optional[str] = None
    scan_results = None
    try:
        scan_results = scan_runner(url, recheck.scan_session_id)
    except Exception as exc:  # noqa: BLE001 - record any scan failure as an error verdict
        scan_error = str(exc)

    verdict = evaluate_recheck(req.deployment_type, scan_results, scan_error=scan_error)
    recheck.status = verdict.status
    recheck.expected_signal = verdict.expected_signal
    recheck.detected = verdict.detected
    recheck.summary = (verdict.summary or "")[:1000]
    recheck.completed_at = datetime.now(timezone.utc)
    db.add(recheck)
    db.commit()
    db.refresh(recheck)
    return recheck
