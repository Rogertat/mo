"""Deploy request queue routes (WBS 3.1).

Submit -> pending -> approved / rejected (or cancelled). The state machine and
permission helper live in ``services/deploy_request_queue.py``; this router owns
the DB/session work only.

The ``deploy_requests`` table already exists in production (see DeployRequestDB);
column names here match that schema (deployment_type / requested_by_* /
reviewed_by_* / review_comment).

Permissions (WBS 3.1 — reuses the current admin role lock via
``can_approve_deploy``; WBS 3.2 broadens that to reviewer/approver in one place):
- submit / cancel-own: any authenticated user
- list / view all:     approver (admin today) sees all; others see their own
- approve / reject:     approver only (else 403)
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, update
from sqlmodel import Session, desc, select

from database import get_db
from middleware.jwt_auth import get_current_user
from models import (
    ActivityLogDB,
    AutotagConfigureDB,
    DeployRequestDB,
    DeployRequestRecheckDB,
    ProjectDB,
    UserDB,
)
from core.governance.activity_log import actor_fields, log_activity
from core.deploy.bundle import build_deploy_bundle, bundle_to_zip_bytes
from core.deploy.notifications import (
    EVENT_APPROVED,
    EVENT_REJECTED,
    EVENT_SUBMITTED,
    deliver_notifications,
    send_email_smtp,
)
from core.deploy.recheck_runner import NoDeployUrlError, run_recheck_for_request
from core.governance.deploy_authz import (
    DEPLOY_REQUEST_ACTIONS,
    assert_project_read_access,
    is_approval_enabled,
    is_config_connected,
    is_viewer,
)
from core.governance.deploy_request import (
    ACTION_TARGET,
    APPROVED,
    APPROVER_ROLES,
    PENDING,
    InvalidTransition,
    apply_decision,
    available_actions,
    can_approve_deploy,
    can_submit_deploy,
    normalize_status,
    validate_transition,
)
from models.base import utc_now
from core.quick_scan.runner import run_quick_scan_in_thread

logger = logging.getLogger(__name__)

from models.deploy_api_schemas import DeployRequestSubmit, DeployDecision

LABEL_YOU_DO_NOT_HAVE_ACCESS_TO_THIS_REQUEST = "You do not have access to this request"

router = APIRouter(prefix="/api/deploy-requests", tags=["Deploy Request Queue"])
public_router = APIRouter(prefix="/api/public", tags=["Public"])


@public_router.get("/features")
def public_features():
    """Runtime feature flags for the SPA (no auth).

    ``approval_enabled`` mirrors ``APPROVAL_ENABLED`` so the UI can switch
    between queue vs direct-execute without a rebuild.
    """
    return {"approval_enabled": is_approval_enabled()}


# --- Request bodies ----------------------------------------------------------




def get_scan_runner():
    """Injectable credential-free scan runner (WBS 3.3).

    Defaults to the existing 1.0-hardened engine. A dependency so tests stub it
    and the live Playwright run against a real tagged URL stays deferred.
    Signature: ``runner(url: str, scan_session_id: str | None) -> dict``.
    """
    return run_quick_scan_in_thread


def get_notification_sender():
    """Injectable email sender for deploy notifications (WBS 3.5).

    Defaults to the best-effort, default-OFF SMTP sender. A dependency so tests
    inject a recording stub (mock SMTP — no real mail).
    Signature: ``sender(to: str, subject: str, body: str) -> bool``.
    """
    return send_email_smtp


def _approver_emails(db: Session) -> List[str]:
    """Emails of users whose role may approve (the submit-notification recipients).

    Best-effort: a lookup failure must never break submit, so any error yields no
    recipients (notifications are themselves best-effort).
    """
    try:
        rows = db.exec(select(UserDB).where(UserDB.role.in_(list(APPROVER_ROLES)))).all()
        return [str(u.email).strip() for u in rows if getattr(u, "email", None)]
    except Exception as exc:  # noqa: BLE001 - recipient lookup is best-effort
        logger.debug("[deploy-notify] approver lookup failed: %s", exc)
        try:
            db.rollback()  # clear any failed-transaction state (e.g. table absent)
        except Exception:
            pass
        return []


# --- Helpers -----------------------------------------------------------------
def _iso_utc(value: Optional[datetime]) -> Optional[str]:
    """ISO timestamp WITH a UTC offset.

    The DB column is naive (MySQL DATETIME strips tzinfo) but every write is
    UTC (``utc_now``). Serializing the naive value verbatim makes browsers
    parse it as LOCAL time — re-attach UTC so clients convert correctly.
    """
    if not value:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _payload_summary(action: Optional[str], payload: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Reviewer-facing digest of a request's payload (never the full blob)."""
    if not action or not isinstance(payload, dict):
        return None
    row_keys = payload.get("row_keys") or []
    heal_rows = payload.get("heal_rows") or []
    return {
        "heal_url": payload.get("heal_url"),
        "publish_environment": payload.get("publish_environment"),
        "categories": list(payload.get("categories") or []),
        "scenario_ids": list(payload.get("scenario_ids") or []),
        "row_keys": list(row_keys),
        "row_count": len(row_keys or heal_rows),
        "include_base": bool(payload.get("include_base", False)),
        "implementation_id": payload.get("implementation_id"),  # rollback target
    }


def _serialize(req: DeployRequestDB) -> Dict[str, Any]:
    """Plain-dict view of a deploy request (+ the actions valid from its state).

    ``run_status``/``run_completed_at``/``run_error`` come from the PERSISTED
    columns written when a run finishes — never inferred from a live config
    join, which breaks the moment a newer deploy moves the implementation id.
    """
    action = str(req.action or "").strip().lower() or None
    return {
        "id": req.id,
        "project_id": req.project_id,
        "config_id": req.config_id,
        "deployment_type": req.deployment_type,
        "status": req.status,
        "action": action,
        "payload": req.payload,
        "payload_summary": _payload_summary(action, req.payload),
        # Legacy pre-gate rows (action=None) have no reviewed payload to replay.
        "runnable": action in DEPLOY_REQUEST_ACTIONS,
        "run_status": req.run_status,
        "run_completed_at": _iso_utc(req.run_completed_at),
        "run_error": req.run_error,
        "requested_by_user_id": req.requested_by_user_id,
        "requested_by_email": req.requested_by_email,
        "requested_by_role": req.requested_by_role,
        "reviewed_by_user_id": req.reviewed_by_user_id,
        "reviewed_by_email": req.reviewed_by_email,
        "review_comment": req.review_comment,
        "implementation_id": req.implementation_id,
        "available_actions": list(available_actions(req.status)),
        "created_at": _iso_utc(req.created_at),
        "updated_at": _iso_utc(req.updated_at),
    }


def _serialize_enriched(db: Session, rows: List[DeployRequestDB]) -> List[Dict[str, Any]]:
    """_serialize plus reviewer context: project title and whether the project
    has a connected platform config (drives the Approve & Run grey-out)."""
    project_ids = {r.project_id for r in rows if r.project_id is not None}
    titles: Dict[int, Optional[str]] = {}
    connected: Dict[int, bool] = {}
    if project_ids:
        try:
            for project in db.exec(
                select(ProjectDB).where(ProjectDB.id.in_(project_ids))
            ).all():
                titles[project.id] = project.title or project.project_name
            for config in db.exec(
                select(AutotagConfigureDB).where(
                    AutotagConfigureDB.project_id.in_(project_ids)
                )
            ).all():
                if is_config_connected(config):
                    connected[config.project_id] = True
        except Exception as exc:  # noqa: BLE001 - enrichment is display-only
            logger.debug("[deploy-requests] enrichment lookup failed: %s", exc)
            try:
                db.rollback()
            except Exception:
                pass
    out = []
    for req in rows:
        data = _serialize(req)
        data["project_title"] = titles.get(req.project_id)
        data["project_connected"] = bool(connected.get(req.project_id, False))
        out.append(data)
    return out


def _serialize_recheck(rc: DeployRequestRecheckDB) -> Dict[str, Any]:
    """Plain-dict view of a post-deploy re-check."""
    detected = rc.detected if isinstance(rc.detected, dict) else {}
    return {
        "id": rc.id,
        "deploy_request_id": rc.deploy_request_id,
        "project_id": rc.project_id,
        "implementation_id": rc.implementation_id,
        "deployment_type": rc.deployment_type,
        "url": rc.url,
        "status": rc.status,
        "expected_signal": rc.expected_signal,
        "detected": rc.detected,
        "summary": rc.summary,
        "scan_session_id": rc.scan_session_id,
        "created_at": _iso_utc(rc.created_at),
        "completed_at": _iso_utc(rc.completed_at),
        "recheck_method": detected.get("recheck_method"),
        "verification_status": detected.get("verification_status"),
        "regression_detected": bool(detected.get("regression_detected")),
        "last_verified_at": detected.get("last_verified_at"),
        "presence_label": detected.get("presence_label"),
    }


def _owns(req: DeployRequestDB, user: UserDB) -> bool:
    """True when ``user`` is the submitter of ``req``."""
    uid = getattr(user, "id", None)
    if uid is not None and req.requested_by_user_id == uid:
        return True
    email = str(getattr(user, "email", "") or "").strip().lower()
    return bool(email) and str(req.requested_by_email or "").strip().lower() == email


def _get_or_404(db: Session, request_id: int) -> DeployRequestDB:
    req = db.get(DeployRequestDB, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Deploy request not found")
    return req


def _decide(
    db: Session,
    request_id: int,
    action: str,
    comment: Optional[str],
    current_user: UserDB,
    sender=send_email_smtp,
) -> Dict[str, Any]:
    """Shared approve/reject/cancel handler."""
    target = ACTION_TARGET[action]
    req = _get_or_404(db, request_id)

    # Permission: approve/reject need approver; cancel allowed for submitter too.
    if action == "cancel":
        if not (_owns(req, current_user) or can_approve_deploy(current_user)):
            raise HTTPException(status_code=403, detail="You cannot cancel this request")
    else:
        if not can_approve_deploy(current_user):
            raise HTTPException(
                status_code=403, detail="You are not allowed to approve or reject deploy requests"
            )
        # Separation of duties: no one (incl. admin) may review their own request.
        if _owns(req, current_user):
            raise HTTPException(
                status_code=403,
                detail="You cannot review your own deploy request (separation of duties)",
            )

    try:
        validate_transition(req.status, target)
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    # The requester's view depends on the reason — enforce it at the contract,
    # not just in the reject dialog. (After the transition check so terminal
    # rows keep answering 409, the more meaningful error.)
    if action == "reject" and not str(comment or "").strip():
        raise HTTPException(status_code=422, detail="A reason is required to reject a deploy request")

    actor_id, actor_email = actor_fields(current_user)
    updates = apply_decision(
        target=target,
        actor_id=actor_id,
        actor_email=actor_email,
        note=comment,
    )
    # Conditional UPDATE: two concurrent reviewers cannot both decide — the
    # second write finds the row no longer pending and 409s instead of
    # silently overwriting a terminal decision.
    result = db.execute(
        update(DeployRequestDB)
        .where(DeployRequestDB.id == req.id)
        .where(DeployRequestDB.status == PENDING)
        .values(**updates, updated_at=datetime.now(timezone.utc))
    )
    db.commit()
    if getattr(result, "rowcount", 0) == 0:
        db.refresh(req)
        raise HTTPException(
            status_code=409,
            detail=f"Request is already '{normalize_status(req.status)}' (decided concurrently)",
        )
    db.refresh(req)

    log_activity(
        db,
        actor=current_user,
        category="deploy",
        action=f"DEPLOY_REQUEST_{action.upper()}",
        description=f"{action.capitalize()}d deploy request {req.id} for project {req.project_id}",
        details={
            "deploy_request_id": req.id,
            "project_id": req.project_id,
            "config_id": req.config_id,
            "status": req.status,
        },
    )

    # WBS 3.5: notify the requester on approve/reject (best-effort; cancel is silent).
    if action in ("approve", "reject"):
        event = EVENT_APPROVED if action == "approve" else EVENT_REJECTED
        deliver_notifications(event, _serialize(req), [req.requested_by_email], sender=sender)

    return _serialize(req)


# --- Routes ------------------------------------------------------------------
@router.post("", response_model=Dict[str, Any])
def submit_deploy_request(
    payload: DeployRequestSubmit = Body(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    sender=Depends(get_notification_sender),
):
    """Submit a new deploy request (status=pending).

    Approval-gate submits carry ``action`` ('heal' | 'rollback') plus the
    verbatim trigger body as ``payload`` so Approve & Run replays exactly what
    was reviewed. Action-less submits keep the pre-gate contract and produce
    legacy rows that Approve & Run refuses to execute.
    """
    if not can_submit_deploy(current_user):
        raise HTTPException(status_code=403, detail="You are not allowed to submit deploy requests")

    action = str(payload.action or "").strip().lower() or None
    if action is not None:
        if action not in DEPLOY_REQUEST_ACTIONS:
            raise HTTPException(
                status_code=422,
                detail=f"action must be one of {sorted(DEPLOY_REQUEST_ACTIONS)}",
            )
        if not isinstance(payload.payload, dict) or not payload.payload:
            raise HTTPException(
                status_code=422,
                detail="payload (the trigger body to replay on approval) is required with action",
            )

    config_id = payload.config_id
    if action is not None:
        # Editors may only file requests against projects they can see — without
        # this, small sequential ids let anyone queue runnable work on any
        # tenant's site. (Legacy action-less rows are never runnable, so the
        # pre-gate submit contract below stays untouched.)
        project = db.get(ProjectDB, payload.project_id)
        assert_project_read_access(project, current_user)

        if config_id is not None:
            config = db.get(AutotagConfigureDB, config_id)
            if not config:
                raise HTTPException(status_code=404, detail="Configuration not found")
            if config.project_id != payload.project_id:
                raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")
        else:
            # P3: a request must ALWAYS file, connected or not. Reuse the
            # project's newest config; otherwise create a placeholder row the
            # admin's later Save Configuration fills (run-time resolution
            # re-points the run to the connected config).
            newest = db.exec(
                select(AutotagConfigureDB)
                .where(AutotagConfigureDB.project_id == payload.project_id)
                .order_by(desc(AutotagConfigureDB.created_at), desc(AutotagConfigureDB.id))
            ).first()
            if newest is not None:
                config_id = newest.id
            else:
                placeholder = AutotagConfigureDB(
                    project_id=payload.project_id,
                    auto_tag_status="pending_connection",
                )
                db.add(placeholder)
                db.commit()
                db.refresh(placeholder)
                config_id = placeholder.id
    elif config_id is None:
        # Legacy pre-gate contract: action-less submits must name their config.
        raise HTTPException(status_code=422, detail="config_id is required")

    actor_id, actor_email = actor_fields(current_user)
    req = DeployRequestDB(
        project_id=payload.project_id,
        config_id=config_id,
        deployment_type=(payload.deployment_type or "adobe").strip().lower(),
        status="pending",
        action=action,
        payload=payload.payload if action is not None else None,
        requested_by_user_id=actor_id,
        requested_by_email=actor_email,
        requested_by_role=str(getattr(current_user, "role", "") or "").strip().lower() or None,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    log_activity(
        db,
        actor=current_user,
        category="deploy",
        action="DEPLOY_REQUEST_SUBMIT",
        description=f"Submitted deploy request {req.id} for project {req.project_id}",
        details={
            "deploy_request_id": req.id,
            "project_id": req.project_id,
            "config_id": req.config_id,
            "deployment_type": req.deployment_type,
        },
    )

    # WBS 3.5: notify approvers that a request awaits review (best-effort).
    deliver_notifications(EVENT_SUBMITTED, _serialize(req), _approver_emails(db), sender=sender)

    return _serialize(req)


@router.get("", response_model=List[Dict[str, Any]])
def list_deploy_requests(
    project_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """List deploy requests.

    Approvers see all; viewers see all READ-ONLY (they observe the whole
    system, so audit-row chips must render for them too); everyone else sees
    only their own requests — matched by user id OR case-insensitive email, so
    an email rename never strands a submitter's history.
    """
    from db.query.deploy_request_queries import list_deploy_requests

    if can_approve_deploy(current_user) or is_viewer(current_user):
        rows = list_deploy_requests(
            db, project_id=project_id, status=status
        )
    else:
        email = str(getattr(current_user, "email", "") or "").strip().lower()
        uid = getattr(current_user, "id", None)
        rows = list_deploy_requests(
            db,
            project_id=project_id,
            status=status,
            requested_by_user_id=uid,
            requested_by_email_ci=email,
        )
    return _serialize_enriched(db, rows)


@router.get("/{request_id}", response_model=Dict[str, Any])
def get_deploy_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Fetch a single deploy request (approver, the submitter, or a viewer read-only)."""
    req = _get_or_404(db, request_id)
    if not (
        can_approve_deploy(current_user)
        or is_viewer(current_user)
        or _owns(req, current_user)
    ):
        raise HTTPException(status_code=403, detail=LABEL_YOU_DO_NOT_HAVE_ACCESS_TO_THIS_REQUEST)
    return _serialize_enriched(db, [req])[0]


@router.post("/{request_id}/approve", response_model=Dict[str, Any])
def approve_deploy_request(
    request_id: int,
    payload: DeployDecision = Body(default=DeployDecision()),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    sender=Depends(get_notification_sender),
):
    """Approve a pending deploy request (approver only)."""
    return _decide(db, request_id, "approve", payload.comment, current_user, sender=sender)


@router.post("/{request_id}/reject", response_model=Dict[str, Any])
def reject_deploy_request(
    request_id: int,
    payload: DeployDecision = Body(default=DeployDecision()),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    sender=Depends(get_notification_sender),
):
    """Reject a pending deploy request (approver only)."""
    return _decide(db, request_id, "reject", payload.comment, current_user, sender=sender)


@router.post("/{request_id}/cancel", response_model=Dict[str, Any])
def cancel_deploy_request(
    request_id: int,
    payload: DeployDecision = Body(default=DeployDecision()),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Cancel a pending deploy request (the submitter or an approver)."""
    return _decide(db, request_id, "cancel", payload.comment, current_user)


# --- Post-deploy re-check (WBS 3.3) ------------------------------------------
@router.post("/{request_id}/recheck", response_model=Dict[str, Any])
def recheck_deploy_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    scan_runner=Depends(get_scan_runner),
):
    """Run a credential-free post-deploy re-check and link the result to the request.

    Reuses the existing analytics scanner against the project's deployed URL;
    persists a ``deploy_request_rechecks`` row tied to this request. Allowed for
    the submitter or an approver; the request must be ``approved``.
    """
    req = _get_or_404(db, request_id)
    if not (can_approve_deploy(current_user) or _owns(req, current_user)):
        raise HTTPException(status_code=403, detail=LABEL_YOU_DO_NOT_HAVE_ACCESS_TO_THIS_REQUEST)
    if normalize_status(req.status) != APPROVED:
        raise HTTPException(
            status_code=409,
            detail="A deploy request can only be re-checked once it is approved",
        )

    # Shared with the scheduled re-check (3.6). The real Playwright run against a
    # live tagged URL is deferred; tests inject a stub via get_scan_runner.
    try:
        recheck = run_recheck_for_request(db, req, scan_runner=scan_runner)
    except NoDeployUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_activity(
        db,
        actor=current_user,
        category="audit",
        action="DEPLOY_REQUEST_RECHECK",
        description=f"Re-checked deploy request {req.id} for project {req.project_id}: {recheck.status}",
        details={
            "deploy_request_id": req.id,
            "recheck_id": recheck.id,
            "status": recheck.status,
            "url": recheck.url,
        },
    )
    return _serialize_recheck(recheck)


@router.get("/{request_id}/rechecks", response_model=List[Dict[str, Any]])
def list_deploy_request_rechecks(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """List the re-checks recorded for a deploy request (submitter or approver)."""
    req = _get_or_404(db, request_id)
    if not (can_approve_deploy(current_user) or _owns(req, current_user)):
        raise HTTPException(status_code=403, detail=LABEL_YOU_DO_NOT_HAVE_ACCESS_TO_THIS_REQUEST)
    from db.query.deploy_request_queries import list_rechecks_for_request

    rows = list_rechecks_for_request(db, request_id)
    return [_serialize_recheck(r) for r in rows]


# --- Download package (WBS 3.4) ----------------------------------------------
def _collect_activity_log(db: Session, req: DeployRequestDB) -> List[Dict[str, Any]]:
    """Activity-log entries (deploy trail) for this request.

    ``ActivityLogDB.details`` is JSON; filter in Python by deploy_request_id for
    DB portability. Bounded by category + a generous cap (a download is rare and
    not a hot path).
    """
    from db.query.activity_queries import list_activity_by_categories

    rows = list_activity_by_categories(db, ["deploy", "audit"], limit=5000)
    out: List[Dict[str, Any]] = []
    for r in rows:
        details = r.details if isinstance(r.details, dict) else {}
        if details.get("deploy_request_id") == req.id:
            out.append(
                {
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "category": r.category,
                    "action": r.action,
                    "description": r.description,
                    "actor_email": r.actor_email,
                    "details": details,
                }
            )
    return out


def _collect_execution_log(db: Session, req: DeployRequestDB) -> Optional[Dict[str, Any]]:
    """The linked config's deploy execution log (config-scoped; best-effort)."""
    if not req.config_id:
        return None
    config = db.get(AutotagConfigureDB, req.config_id)
    if not config:
        return None
    raw_logs = config.implementation_logs
    try:
        parsed_logs = json.loads(raw_logs) if isinstance(raw_logs, str) else raw_logs
    except (ValueError, TypeError):
        parsed_logs = raw_logs  # keep raw if it isn't valid JSON
    return {
        "config_id": req.config_id,
        "note": "Config-scoped: reflects the latest deploy run of this config, not necessarily this exact request.",
        "auto_tag_status": config.auto_tag_status,
        "deployment_status": config.deployment_status,
        "implementation_logs": parsed_logs,
        "completion_details": config.completion_details,
    }


@router.get("/{request_id}/bundle")
def download_deploy_request_bundle(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Download a per-request package (zip): the request + its re-checks (audit
    results) + its deploy log + the linked config's execution log.

    Reads existing data only; nothing is persisted. Allowed for the submitter or
    an approver (same access as viewing the request).
    """
    req = _get_or_404(db, request_id)
    if not (can_approve_deploy(current_user) or _owns(req, current_user)):
        raise HTTPException(status_code=403, detail=LABEL_YOU_DO_NOT_HAVE_ACCESS_TO_THIS_REQUEST)

    rechecks = db.exec(
        select(DeployRequestRecheckDB)
        .where(DeployRequestRecheckDB.deploy_request_id == req.id)
        .order_by(DeployRequestRecheckDB.created_at)
    ).all()
    manifest = build_deploy_bundle(
        deploy_request=_serialize(req),
        rechecks=[_serialize_recheck(r) for r in rechecks],
        activity_log=_collect_activity_log(db, req),
        execution_log=_collect_execution_log(db, req),
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    zip_bytes = bundle_to_zip_bytes(manifest)

    log_activity(
        db,
        actor=current_user,
        category="audit",
        action="DEPLOY_REQUEST_BUNDLE_DOWNLOAD",
        description=f"Downloaded bundle for deploy request {req.id} (project {req.project_id})",
        details={"deploy_request_id": req.id, "project_id": req.project_id},
    )

    filename = f"deploy-request-{req.id}-bundle.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
