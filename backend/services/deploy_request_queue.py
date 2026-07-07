"""Deploy request queue — pure state machine + permission helper (WBS 3.1).

This module is intentionally DB-free so the queue's logic can be unit-tested
without a database or FastAPI. The router (``routers/deploy_request_routes.py``)
owns the ORM/session work and calls into the helpers here.

State machine:

    pending ──approve──► approved   (terminal)
       │   ──reject───► rejected    (terminal)
       └── ──cancel───► cancelled   (terminal)

Approved/rejected/cancelled are terminal: no further transitions. (The actual
deploy run, when later bound to an approved request, is tracked separately via
``DeployRequestDB.implementation_id`` — it does not re-open the queue state.)
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional


# --- Status constants --------------------------------------------------------
PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"
CANCELLED = "cancelled"

ALL_STATUSES = (PENDING, APPROVED, REJECTED, CANCELLED)

# From each status, the set of statuses it may transition to.
ALLOWED_TRANSITIONS: Dict[str, frozenset] = {
    PENDING: frozenset({APPROVED, REJECTED, CANCELLED}),
    APPROVED: frozenset(),
    REJECTED: frozenset(),
    CANCELLED: frozenset(),
}

# Statuses with no outbound transitions.
TERMINAL_STATUSES = frozenset(
    status for status, targets in ALLOWED_TRANSITIONS.items() if not targets
)

# Action -> target status, for the decision endpoints.
ACTION_TARGET: Dict[str, str] = {
    "approve": APPROVED,
    "reject": REJECTED,
    "cancel": CANCELLED,
}


class InvalidTransition(ValueError):
    """Raised when a requested status transition is not allowed."""


def normalize_status(status: Optional[str]) -> str:
    """Lower/trim a status string; '' for None so comparisons are predictable."""
    return str(status or "").strip().lower()


def is_terminal(status: Optional[str]) -> bool:
    """True when the status has no outbound transitions."""
    return normalize_status(status) in TERMINAL_STATUSES


def can_transition(current: Optional[str], target: Optional[str]) -> bool:
    """True when ``current`` may move to ``target`` per ALLOWED_TRANSITIONS."""
    cur = normalize_status(current)
    tgt = normalize_status(target)
    if cur not in ALLOWED_TRANSITIONS:
        return False
    return tgt in ALLOWED_TRANSITIONS[cur]


def validate_transition(current: Optional[str], target: Optional[str]) -> None:
    """Raise InvalidTransition with a clear message when the move is illegal."""
    cur = normalize_status(current)
    tgt = normalize_status(target)
    if tgt not in ALL_STATUSES:
        raise InvalidTransition(f"Unknown target status '{target}'")
    if cur not in ALLOWED_TRANSITIONS:
        raise InvalidTransition(f"Unknown current status '{current}'")
    if not can_transition(cur, tgt):
        if cur in TERMINAL_STATUSES:
            raise InvalidTransition(
                f"Request is already '{cur}' (terminal); cannot move to '{tgt}'"
            )
        raise InvalidTransition(f"Cannot move request from '{cur}' to '{tgt}'")


def apply_decision(
    *,
    target: str,
    actor_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the field updates to apply for a decision transition.

    Pure: returns a dict the caller writes onto the ORM row. The caller is
    expected to have already validated the transition (or this raises). The
    decision timestamp is not returned here — the row's ``updated_at`` carries
    it, matching the production ``deploy_requests`` schema (no separate
    reviewed_at column). Field names mirror that schema (``reviewed_by_*`` /
    ``review_comment``).
    """
    tgt = normalize_status(target)
    if tgt not in ALL_STATUSES:
        raise InvalidTransition(f"Unknown target status '{target}'")
    stripped_note = str(note).strip() if note is not None else ""
    return {
        "status": tgt,
        "reviewed_by_user_id": actor_id,
        "reviewed_by_email": actor_email,
        "review_comment": stripped_note or None,  # whitespace-only -> None
    }


# --- Permission helpers ------------------------------------------------------
# Single source of truth for deploy-request permissions, grounded in the REAL
# production role vocabulary (users.role): viewer, admin, reviewer, auditor,
# publisher, editor. Routes call these helpers and never hard-code roles.
#
# WBS 3.2 (from live data): the `reviewer` role is the one that reviews deploys
# in production (admin kept as superuser); everyone except the read-only
# `viewer` role may submit.

# Who may approve/reject (and therefore see all requests).
APPROVER_ROLES = frozenset({"admin", "reviewer"})

# Who may submit a deploy request (every role except read-only `viewer`).
SUBMITTER_ROLES = frozenset({"admin", "reviewer", "auditor", "editor", "publisher"})


def _user_role(user: Any) -> str:
    return str(getattr(user, "role", "") or "").strip().lower()


def can_approve_deploy(user: Any) -> bool:
    """True when the user may approve/reject deploy requests (and view all).

    Role gate only. Separation-of-duties (a user may not review their OWN
    request) is enforced at the route layer, applies to every approver
    including admin, and is independent of this check.
    """
    if user is None:
        return False
    return _user_role(user) in APPROVER_ROLES


def can_submit_deploy(user: Any) -> bool:
    """True when the user may submit a deploy request (non-`viewer` roles)."""
    if user is None:
        return False
    return _user_role(user) in SUBMITTER_ROLES


def available_actions(current: Optional[str]) -> Iterable[str]:
    """The decision actions valid from ``current`` (for UI/clients)."""
    cur = normalize_status(current)
    return tuple(
        action for action, target in ACTION_TARGET.items() if can_transition(cur, target)
    )
