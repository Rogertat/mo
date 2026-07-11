"""Unit tests for the deploy request queue state machine (WBS 3.1).

Pure logic — no DB, no FastAPI. Covers the transition matrix, terminal guards,
the decision-field stamping, the approver permission matrix, and the
available-actions helper used by clients/UI.
"""

from types import SimpleNamespace

import pytest

from core.governance.deploy_request import (
    ACTION_TARGET,
    ALL_STATUSES,
    ALLOWED_TRANSITIONS,
    APPROVED,
    APPROVER_ROLES,
    CANCELLED,
    InvalidTransition,
    PENDING,
    REJECTED,
    SUBMITTER_ROLES,
    TERMINAL_STATUSES,
    apply_decision,
    available_actions,
    can_approve_deploy,
    can_submit_deploy,
    can_transition,
    is_terminal,
    normalize_status,
    validate_transition,
)


# --------------------------------------------------------------------------- #
# Transition matrix
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("target", [APPROVED, REJECTED, CANCELLED])
def test_pending_can_move_to_each_decision(target):
    assert can_transition(PENDING, target) is True


@pytest.mark.parametrize("current", [APPROVED, REJECTED, CANCELLED])
@pytest.mark.parametrize("target", ALL_STATUSES)
def test_terminal_states_have_no_outbound_transitions(current, target):
    assert can_transition(current, target) is False


def test_pending_cannot_self_transition():
    assert can_transition(PENDING, PENDING) is False


def test_unknown_current_status_is_not_transitionable():
    assert can_transition("bogus", APPROVED) is False


def test_transition_is_case_and_whitespace_insensitive():
    assert can_transition("  Pending ", " Approved ") is True


def test_terminal_status_set_matches_allowed_transitions():
    assert TERMINAL_STATUSES == frozenset(
        s for s, targets in ALLOWED_TRANSITIONS.items() if not targets
    )
    assert PENDING not in TERMINAL_STATUSES
    for s in (APPROVED, REJECTED, CANCELLED):
        assert is_terminal(s) is True
    assert is_terminal(PENDING) is False


# --------------------------------------------------------------------------- #
# validate_transition (the source of the route's 409)
# --------------------------------------------------------------------------- #
def test_validate_transition_ok_does_not_raise():
    validate_transition(PENDING, APPROVED)  # no exception


def test_validate_transition_rejects_terminal_with_clear_message():
    with pytest.raises(InvalidTransition) as exc:
        validate_transition(APPROVED, REJECTED)
    assert "terminal" in str(exc.value).lower()


def test_validate_transition_rejects_unknown_target():
    with pytest.raises(InvalidTransition):
        validate_transition(PENDING, "published")


def test_validate_transition_rejects_unknown_current():
    with pytest.raises(InvalidTransition):
        validate_transition("weird", APPROVED)


def test_validate_transition_rejects_pending_self_move():
    with pytest.raises(InvalidTransition):
        validate_transition(PENDING, PENDING)


# --------------------------------------------------------------------------- #
# apply_decision (pure field stamping)
# --------------------------------------------------------------------------- #
def test_apply_decision_stamps_all_fields():
    updates = apply_decision(
        target=APPROVED, actor_id=7, actor_email="boss@x.com", note="  ship it "
    )
    assert updates == {
        "status": APPROVED,
        "reviewed_by_user_id": 7,
        "reviewed_by_email": "boss@x.com",
        "review_comment": "ship it",  # trimmed
    }


def test_apply_decision_empty_note_becomes_none():
    updates = apply_decision(target=REJECTED, note="   ")
    assert updates["review_comment"] is None
    assert updates["status"] == REJECTED
    assert updates["reviewed_by_user_id"] is None


def test_apply_decision_rejects_unknown_target():
    with pytest.raises(InvalidTransition):
        apply_decision(target="published")


# --------------------------------------------------------------------------- #
# Permission matrix — grounded in the REAL production role vocabulary (WBS 3.2):
# users.role ∈ {admin, reviewer, auditor, editor, publisher, viewer}.
# Approve/reject: admin + reviewer. Submit: everyone except viewer.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "role,can_approve,can_submit",
    [
        ("admin", True, True),
        ("reviewer", True, True),
        ("auditor", False, True),
        ("editor", False, True),
        ("publisher", False, True),
        ("viewer", False, False),
        ("unknown_role", False, False),
        ("", False, False),
        (None, False, False),
    ],
)
def test_role_action_matrix(role, can_approve, can_submit):
    user = SimpleNamespace(role=role)
    assert can_approve_deploy(user) is can_approve
    assert can_submit_deploy(user) is can_submit


@pytest.mark.parametrize("role", ["admin", "Admin", "  ADMIN ", "reviewer", " Reviewer "])
def test_can_approve_deploy_is_case_and_whitespace_insensitive(role):
    assert can_approve_deploy(SimpleNamespace(role=role)) is True


def test_permission_helpers_handle_none_user():
    assert can_approve_deploy(None) is False
    assert can_submit_deploy(None) is False


def test_role_sets_match_live_data():
    # Approver = reviewer (the role that reviews in prod) + admin (superuser).
    assert APPROVER_ROLES == frozenset({"admin", "reviewer"})
    # Submitters = every real role except read-only viewer.
    assert SUBMITTER_ROLES == frozenset({"admin", "reviewer", "auditor", "editor", "publisher"})
    # Every approver is also allowed to submit.
    assert APPROVER_ROLES <= SUBMITTER_ROLES


# --------------------------------------------------------------------------- #
# available_actions + action mapping
# --------------------------------------------------------------------------- #
def test_available_actions_for_pending():
    assert set(available_actions(PENDING)) == {"approve", "reject", "cancel"}


@pytest.mark.parametrize("status", [APPROVED, REJECTED, CANCELLED])
def test_available_actions_empty_for_terminal(status):
    assert available_actions(status) == ()


def test_action_target_mapping():
    assert ACTION_TARGET == {"approve": APPROVED, "reject": REJECTED, "cancel": CANCELLED}


def test_normalize_status_handles_none():
    assert normalize_status(None) == ""
    assert normalize_status("  Approved ") == "approved"
