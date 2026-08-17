"""Deploy authorization + approval-run binding (roles & manager-approval gate).

Companion to the DB-free state machine in ``core.governance.deploy_request``:
that module owns queue-state logic and stays free of ORM/HTTP concerns; this
module owns the ROLE gates applied across the deploy surface and the DB-facing
consume-once binding between an approved request and the run that executes it
(one approval buys exactly one run). Helpers here raise ``HTTPException``
directly — same convention as the access asserts in ``base_controller`` — so
the many trigger/rollback call sites stay one line each.

Consume ordering contract (approval-burning prevention): callers must finish
every precondition that can fail cheaply — config validation, rollback
eligibility, the Launch property deploy lock — BEFORE calling
``consume_approved_request``. A consumed approval is only released again via
``release_consumed_request`` in the narrow consume→dispatch failure window;
once a run has been dispatched, its outcome is recorded on the request row
(``record_deploy_request_run_outcome``) and a failed run requires a fresh
request.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Optional, Tuple

from fastapi import Depends, HTTPException
from sqlalchemy import or_, update
from sqlmodel import Session, desc, select

from models import AutotagConfigureDB, DeployRequestDB, ProjectDB, UserDB
from models.base import utc_now
from core.governance.deploy_request import APPROVED, can_submit_deploy, normalize_status
from env_defaults import env_approval_enabled

logger = logging.getLogger(__name__)


# --- Role vocabulary ----------------------------------------------------------
ADMIN_ONLY_DETAIL = "Only admins can perform this action."
DEPLOY_FORBIDDEN_DETAIL = (
    "Only admins run deploys and rollbacks directly. "
    "Editors: submit a deploy request for admin approval instead."
)
VIEWER_READONLY_DETAIL = (
    "Viewers have read-only access. This action requires an editor or admin account."
)
CONNECT_ADMIN_ONLY_DETAIL = (
    "Only admins manage platform connections. "
    "Editors: request Auto Heal from the audit page — an admin connects and approves."
)
NO_ALLOWED_DOMAIN_DETAIL = "No allowed domain configured for this user"


# Queue-run action vocabulary (DeployRequestDB.action).
ACTION_HEAL = "heal"
ACTION_ROLLBACK = "rollback"
DEPLOY_REQUEST_ACTIONS = frozenset({ACTION_HEAL, ACTION_ROLLBACK})

# Run-outcome vocabulary (DeployRequestDB.run_status).
RUN_RUNNING = "running"
RUN_COMPLETED = "completed"
RUN_FAILED = "failed"
RUN_ROLLED_BACK = "rolled_back"
RUN_STATUSES = frozenset({RUN_RUNNING, RUN_COMPLETED, RUN_FAILED, RUN_ROLLED_BACK})
TERMINAL_RUN_STATUSES = frozenset({RUN_COMPLETED, RUN_FAILED, RUN_ROLLED_BACK})


def _role(user: Any) -> str:
    return str(getattr(user, "role", "") or "").strip().lower()


def is_admin(user: Any) -> bool:
    return _role(user) == "admin"


def is_editor(user: Any) -> bool:
    return _role(user) == "editor"


def is_viewer(user: Any) -> bool:
    return _role(user) == "viewer"


def is_approval_enabled() -> bool:
    """True when the manager-approval queue is required (``APPROVAL_ENABLED``).

    Single process-wide switch — heal/rollback executors and the public features
    endpoint both call this so backend + frontend stay in lockstep without
    redeploying code.
    """
    return env_approval_enabled()


def require_admin(user: Any, detail: str = ADMIN_ONLY_DETAIL) -> None:
    """403 unless the user is an admin."""
    if not is_admin(user):
        raise HTTPException(status_code=403, detail=detail)


def require_admin_deployer(user: Any) -> None:
    """403 on admin-only deploy surfaces (connect, greenfield, property writes).

    Always admin-gated — independent of ``APPROVAL_ENABLED``. Heal/rollback
    triggers use ``require_deploy_executor`` instead so editors can run
    immediately when the approval gate is off.
    """
    require_admin(user, DEPLOY_FORBIDDEN_DETAIL)


def require_deploy_executor(user: Any) -> None:
    """Gate heal/rollback (and cancel) endpoints.

    * Admin: always allowed.
    * Viewer: always denied.
    * Editor (and other submitter roles): allowed only when
      ``APPROVAL_ENABLED=false``; otherwise directed to the deploy-request queue.
    """
    if is_viewer(user):
        raise HTTPException(status_code=403, detail=VIEWER_READONLY_DETAIL)
    if is_admin(user):
        return
    if not is_approval_enabled() and can_submit_deploy(user):
        return
    raise HTTPException(status_code=403, detail=DEPLOY_FORBIDDEN_DETAIL)


def deny_viewer_write(user: Any) -> None:
    """403 for viewers on any mutating endpoint (checked before ownership)."""
    if is_viewer(user):
        raise HTTPException(status_code=403, detail=VIEWER_READONLY_DETAIL)


AUDIT_OPERATOR_DETAIL = "This action requires an admin, editor, or viewer account."


def require_audit_operator(user: Any) -> None:
    """Admin, editor, and viewer may run audits. Does not grant heal or config."""
    role = _role(user)
    if role in {"admin", "editor", "viewer"}:
        return
    raise HTTPException(status_code=403, detail=AUDIT_OPERATOR_DETAIL)


def normalize_domain_like_input(value: Optional[str]) -> Optional[str]:
    """Normalize URL/host input to a bare domain (lowercase, no scheme/path)."""
    if not value:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    if text.startswith("http://"):
        text = text[7:]
    elif text.startswith("https://"):
        text = text[8:]
    if text.startswith("www."):
        text = text[4:]
    text = text.split("#")[0].split("?")[0].split("/")[0].strip()
    return text or None


def assert_viewer_url_allowed(user: Any, url: str) -> None:
    """Architecture §14.1 — viewers may audit only URLs under ``allowed_domain``.

    Editors and admins are unrestricted. Missing ``allowed_domain`` on a viewer
    is a hard deny (same detail as project create).
    """
    if not is_viewer(user):
        return
    allowed = normalize_domain_like_input(getattr(user, "allowed_domain", None))
    if not allowed:
        raise HTTPException(status_code=403, detail=NO_ALLOWED_DOMAIN_DETAIL)
    requested = normalize_domain_like_input(url)
    if not requested or (
        requested != allowed and not requested.endswith(f".{allowed}")
    ):
        raise HTTPException(
            status_code=403,
            detail=f"Only domain '{allowed}' is allowed for your account",
        )


def assert_project_read_access(project: Optional[ProjectDB], user: UserDB) -> None:
    """Read-scope rule: admins and viewers read every project; editors (and any
    legacy role) read only projects they own (case-insensitive email match)."""
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    if is_admin(user) or is_viewer(user):
        return
    owner = str(getattr(project, "owner", "") or "").strip().lower()
    email = str(getattr(user, "email", "") or "").strip().lower()
    if owner and email and owner == email:
        return
    raise HTTPException(status_code=403, detail="You do not have access to this project")


# --- Platform-connection probe (P1 grey-out / P3 placeholder resolution) ------
def is_config_connected(config: Optional[AutotagConfigureDB]) -> bool:
    """True when the config row carries a usable platform credential set.

    "Connected" means Save Configuration stored real credentials: an Adobe
    client secret (Launch / AEP Web SDK) or a GTM refresh token. Placeholder
    rows created at request-submit time have an empty schema and stay
    not-connected until an admin saves the connection.
    """
    if config is None:
        return False
    raw = getattr(config, "auto_tag_schema_details", None)
    if not raw:
        return False
    try:
        schema = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return False
    if not isinstance(schema, dict):
        return False
    adobe_secret = str(schema.get("client_secret") or schema.get("secret") or "").strip()
    gtm_token = str(schema.get("gtm_refresh_token") or "").strip()
    return bool(adobe_secret or gtm_token)


def resolve_runnable_config(
    db: Session, project_id: int, requested_config_id: Optional[int]
) -> Tuple[Optional[AutotagConfigureDB], bool]:
    """Resolve the config a run should actually use (P3 run-time resolution).

    Returns ``(config, changed)``. The requested config wins when it is
    connected; otherwise the project's newest connected config is returned
    (``changed=True`` — callers re-point the request row). When nothing on the
    project is connected the requested row comes back unchanged so the caller's
    own validation produces its normal error.
    """
    requested = (
        db.get(AutotagConfigureDB, requested_config_id) if requested_config_id else None
    )
    if requested is not None and is_config_connected(requested):
        return requested, False

    rows = db.exec(
        select(AutotagConfigureDB)
        .where(AutotagConfigureDB.project_id == project_id)
        .order_by(desc(AutotagConfigureDB.created_at), desc(AutotagConfigureDB.id))
    ).all()
    for cfg in rows:
        if is_config_connected(cfg):
            changed = requested is None or cfg.id != requested.id
            return cfg, changed
    return requested, False


# --- Consume-once binding ------------------------------------------------------
def consume_approved_request(
    db: Session,
    deploy_request_id: int,
    *,
    config_id: int,
    action: str,
    implementation_id: str,
) -> DeployRequestDB:
    """Bind an approved deploy request to exactly one run (consume-once).

    Precondition errors (wrong action/config/status, already consumed) raise
    409 with a precise detail; a blank run id raises 422. The consume itself is
    an atomic conditional UPDATE — under a race exactly one caller wins and the
    loser gets 409 even if its pre-checks read a stale row. On success the row
    is stamped with the run id and ``run_status='running'``.
    """
    impl = str(implementation_id or "").strip()
    if not impl:
        raise HTTPException(
            status_code=422,
            detail="A non-empty run id is required to consume a deploy approval",
        )

    req = db.get(DeployRequestDB, deploy_request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Deploy request not found")

    req_action = str(getattr(req, "action", "") or "").strip().lower()
    if not req_action:
        raise HTTPException(
            status_code=409,
            detail=(
                "This request predates action tracking and cannot be run; "
                "ask the requester to submit a new request"
            ),
        )
    wanted = str(action or "").strip().lower()
    if req_action != wanted:
        raise HTTPException(
            status_code=409,
            detail=f"This approval is for '{req_action}', not '{wanted}'",
        )
    if str(req.config_id) != str(config_id):
        raise HTTPException(
            status_code=409,
            detail="This approval belongs to a different configuration",
        )

    status = normalize_status(req.status)
    if status != APPROVED:
        raise HTTPException(
            status_code=409,
            detail=f"Deploy request {req.id} is '{status or 'unknown'}', not approved",
        )
    if str(req.implementation_id or "").strip():
        raise HTTPException(
            status_code=409,
            detail=f"This approval was already used by run {req.implementation_id}",
        )

    # Atomic consume: exactly one winner even when pre-checks raced on stale reads.
    result = db.execute(
        update(DeployRequestDB)
        .where(DeployRequestDB.id == deploy_request_id)
        .where(DeployRequestDB.status == APPROVED)
        .where(
            or_(
                DeployRequestDB.implementation_id.is_(None),
                DeployRequestDB.implementation_id == "",
            )
        )
        .values(
            implementation_id=impl,
            run_status=RUN_RUNNING,
            run_completed_at=None,
            run_error=None,
            updated_at=utc_now(),
        )
    )
    db.commit()
    if getattr(result, "rowcount", 0) == 0:
        db.refresh(req)
        used_by = str(req.implementation_id or "").strip()
        detail = (
            f"This approval was already used by run {used_by}"
            if used_by
            else f"Deploy request {req.id} is no longer approved"
        )
        raise HTTPException(status_code=409, detail=detail)

    db.refresh(req)
    return req


def release_consumed_request(
    db: Session, deploy_request_id: int, implementation_id: str
) -> bool:
    """Compensating clear for the consume→dispatch failure window.

    Only un-consumes when the row still carries OUR run id (never clobbers a
    concurrent consumer). Best-effort: returns False instead of raising so
    exception handlers can call it safely.
    """
    impl = str(implementation_id or "").strip()
    if not impl:
        return False
    try:
        result = db.execute(
            update(DeployRequestDB)
            .where(DeployRequestDB.id == deploy_request_id)
            .where(DeployRequestDB.implementation_id == impl)
            .values(
                implementation_id=None,
                run_status=None,
                run_completed_at=None,
                run_error=None,
                updated_at=utc_now(),
            )
        )
        db.commit()
        return getattr(result, "rowcount", 0) > 0
    except Exception as exc:  # noqa: BLE001 - compensation must never mask the original error
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning(
            "[deploy-authz] failed to release consumed request %s: %s",
            deploy_request_id,
            exc,
        )
        return False


def repoint_deploy_request_config(
    db: Session, deploy_request_id: int, project_id: int, requested_config_id: Optional[int]
) -> Optional[int]:
    """Re-point an approved request from a placeholder to the connected config (P3).

    Called by the trigger routes before their own config validation. When the
    request's config was superseded (placeholder filled by /configure, or a GTM
    re-save created a newer row) the queue row is updated so the consume-once
    config match binds against the config that actually runs. Returns the
    effective config id (the requested one when nothing better exists).
    """
    config, changed = resolve_runnable_config(db, project_id, requested_config_id)
    if config is None:
        return requested_config_id
    if changed:
        req = db.get(DeployRequestDB, deploy_request_id)
        if req is not None and str(req.project_id) == str(project_id):
            req.config_id = config.id
            req.updated_at = utc_now()
            db.add(req)
            db.commit()
            logger.info(
                "[deploy-authz] request %s re-pointed from config %s to connected config %s",
                deploy_request_id,
                requested_config_id,
                config.id,
            )
    return config.id


def _probe_heal_config_outcome(config_id: int, implementation_id: str) -> Tuple[str, Optional[str]]:
    """Read a finished heal's truth from its config row (fresh session).

    The legacy Adobe/AEP executor swallows its own exceptions (it logs
    ADOBE_DEPLOY_FAILED and returns None, which the heal orchestrator coerces
    to a 'completed' result), so return values cannot be trusted for P4 — the
    config row is the source of truth: the executors terminally write
    auto_tag_status completed | error | failed.
    """
    try:
        from database import get_db_session

        with get_db_session() as db:
            config = db.get(AutotagConfigureDB, config_id)
            if config is None:
                return RUN_FAILED, "configuration row disappeared during the run"
            if str(config.implementation_id or "") != str(implementation_id):
                # Re-stamped by a newer deploy while we ran; nothing left to read.
                return RUN_FAILED, "could not confirm completion (config was re-stamped)"
            status = str(config.auto_tag_status or "").strip().lower()
            if status == "completed":
                return RUN_COMPLETED, None
            error = None
            raw_error = getattr(config, "error_details", None)
            if raw_error:
                try:
                    parsed = json.loads(raw_error) if isinstance(raw_error, str) else raw_error
                    if isinstance(parsed, dict):
                        error = str(parsed.get("error") or "") or None
                except (ValueError, TypeError):
                    error = str(raw_error)[:500]
            if status in {"error", "failed"}:
                return RUN_FAILED, error or f"run ended with status '{status}'"
            return RUN_FAILED, error or f"run never finalized (status '{status or 'unknown'}')"
    except Exception as exc:  # noqa: BLE001 - probing must never crash the task thread
        logger.warning(
            "[deploy-authz] outcome probe failed for config %s: %s", config_id, exc
        )
        return RUN_FAILED, "could not read the run outcome"


def run_deploy_request_bound_task(
    deploy_request_id: int, implementation_id: str, config_id: int, task
):
    """Background-task wrapper: run a dispatched heal and persist its REAL
    outcome onto the queue row (P4). ``task`` is a zero-arg callable returning
    the heal-orchestrator result dict."""
    try:
        result = task()
    except Exception as exc:  # noqa: BLE001 - outcome must be recorded before re-raising
        record_deploy_request_run_outcome(
            deploy_request_id,
            run_status=RUN_FAILED,
            error=str(exc),
            implementation_id=implementation_id,
        )
        raise

    status = ""
    reason = None
    if isinstance(result, dict):
        status = str(result.get("status") or "").strip().lower()
        reason = str(result.get("reason") or "") or None
    if status == "failed":
        run_status, error = RUN_FAILED, reason or "heal reported failure"
    elif status == "proof_failed_rolled_back":
        run_status, error = RUN_FAILED, "post-heal proof failed; changes were rolled back"
    else:
        # 'completed' results are unreliable (legacy executor swallows errors);
        # read the truth from the config row.
        run_status, error = _probe_heal_config_outcome(config_id, implementation_id)
    record_deploy_request_run_outcome(
        deploy_request_id,
        run_status=run_status,
        error=error,
        implementation_id=implementation_id,
    )
    return result


def _write_run_outcome(
    db: Session,
    deploy_request_id: int,
    outcome: str,
    completed_at: Optional[datetime],
    error: Optional[str],
    implementation_id: Optional[str],
) -> bool:
    req = db.get(DeployRequestDB, deploy_request_id)
    if not req:
        return False
    if implementation_id is not None and str(req.implementation_id or "") != str(
        implementation_id
    ):
        logger.warning(
            "[deploy-authz] stale outcome writer for request %s (row bound to %r, writer had %r)",
            deploy_request_id,
            req.implementation_id,
            implementation_id,
        )
        return False
    req.run_status = outcome
    if outcome in TERMINAL_RUN_STATUSES:
        req.run_completed_at = completed_at or utc_now()
    else:
        req.run_completed_at = None
    req.run_error = str(error)[:1000] if error else None
    req.updated_at = utc_now()
    db.add(req)
    db.commit()
    return True


def record_deploy_request_run_outcome(
    deploy_request_id: Optional[int],
    *,
    run_status: str,
    completed_at: Optional[datetime] = None,
    error: Optional[str] = None,
    implementation_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> bool:
    """Persist a run's real outcome onto its deploy-request row.

    Called from background completion hooks and the sync rollback handlers, so
    it must never raise. Uses a fresh session unless the caller passes ``db``.
    ``implementation_id``, when given, guards against a stale writer stamping a
    row that was since re-bound. ``completed_at`` defaults to now for terminal
    outcomes and stays None for ``running``.
    """
    if not deploy_request_id:
        return False
    outcome = str(run_status or "").strip().lower()
    if outcome not in RUN_STATUSES:
        logger.warning(
            "[deploy-authz] ignoring unknown run outcome %r for request %s",
            run_status,
            deploy_request_id,
        )
        return False
    try:
        if db is not None:
            return _write_run_outcome(
                db, deploy_request_id, outcome, completed_at, error, implementation_id
            )
        from database import get_db_session

        with get_db_session() as fresh:
            return _write_run_outcome(
                fresh, deploy_request_id, outcome, completed_at, error, implementation_id
            )
    except Exception as exc:  # noqa: BLE001 - outcome writes are best-effort by design
        logger.warning(
            "[deploy-authz] failed to record run outcome for request %s: %s",
            deploy_request_id,
            exc,
        )
        return False
