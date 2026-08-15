"""Tests for Deep Scan durable state machine (Phase 4 / E4-S2)."""

from __future__ import annotations

import pytest

from core.audit.deep_scan.state_machine import (
    CANCELLED,
    COMPLETED,
    CREATED,
    DISCOVERING,
    QUEUING_PAGES,
    SCANNING_PAGES,
    DeepScanStateMachine,
    InvalidTransition,
    StaleFenceError,
    clear_state_machine,
    get_state_machine,
)


def test_happy_path_transitions():
    clear_state_machine("sm1")
    sm = DeepScanStateMachine("sm1")
    assert sm.state == CREATED
    sm.transition(DISCOVERING)
    sm.transition(QUEUING_PAGES, fencing_token=sm.fencing_token)
    sm.transition(SCANNING_PAGES, fencing_token=sm.fencing_token)
    assert sm.fencing_token >= 3
    assert sm.state == SCANNING_PAGES


def test_idempotent_same_state():
    sm = DeepScanStateMachine("sm2")
    first = sm.transition(DISCOVERING)
    second = sm.transition(DISCOVERING, fencing_token=first.fencing_token)
    assert second.state == DISCOVERING
    assert second.fencing_token == first.fencing_token


def test_invalid_transition_raises():
    sm = DeepScanStateMachine("sm3")
    with pytest.raises(InvalidTransition):
        sm.transition(COMPLETED)


def test_stale_fence_rejected():
    sm = DeepScanStateMachine("sm4")
    sm.transition(DISCOVERING)
    with pytest.raises(StaleFenceError):
        sm.transition(QUEUING_PAGES, fencing_token=0)


def test_cancel_from_running():
    sm = DeepScanStateMachine("sm5")
    sm.transition(DISCOVERING)
    snap = sm.cancel(fencing_token=sm.fencing_token)
    assert snap.state == CANCELLED


def test_get_state_machine_singleton():
    clear_state_machine("shared")
    a = get_state_machine("shared")
    b = get_state_machine("shared")
    assert a is b
    a.transition(DISCOVERING)
    assert b.state == DISCOVERING
