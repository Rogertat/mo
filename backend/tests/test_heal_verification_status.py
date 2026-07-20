"""Release 1 — canonical verification_status normalization."""

from __future__ import annotations

import pytest

from core.heal.verification_status import (
    DEPLOYING,
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    PUBLISHED_UNVERIFIED,
    ROLLED_BACK,
    VERIFIED,
    VERIFYING,
    normalize_proof_result_status,
    normalize_verification_status,
    resolve_orchestrator_verification_status,
)


@pytest.mark.parametrize(
    "proof,expected",
    [
        (None, None),
        ({"status": "passed"}, VERIFIED),
        ({"status": "PASS"}, VERIFIED),
        ({"status": "verified"}, VERIFIED),
        ({"status": "failed"}, PROOF_FAILED),
        ({"status": "FAIL"}, PROOF_FAILED),
        ({"status": "proof_failed"}, PROOF_FAILED),
        ({"status": "skipped"}, PROOF_INCONCLUSIVE),
        ({"status": "unverifiable"}, PROOF_INCONCLUSIVE),
        ({"status": "LOW_CONFIDENCE"}, PROOF_INCONCLUSIVE),
        ({"status": "timeout"}, PROOF_INCONCLUSIVE),
        ({"status": "bot_block"}, PROOF_INCONCLUSIVE),
        ({"status": "missing_session"}, PROOF_INCONCLUSIVE),
        ({"all_pass": True}, VERIFIED),
        ({"all_pass": False, "summary": {"FAIL": 1}}, PROOF_FAILED),
        ({"all_pass": False, "summary": {"FAIL": 0, "LOW_CONFIDENCE": 1}}, PROOF_INCONCLUSIVE),
    ],
)
def test_normalize_proof_result_status(proof, expected):
    assert normalize_proof_result_status(proof) == expected


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"value": "completed"}, PUBLISHED_UNVERIFIED),
        ({"value": "healed"}, PUBLISHED_UNVERIFIED),
        ({"value": "published"}, PUBLISHED_UNVERIFIED),
        ({"value": "verified"}, PUBLISHED_UNVERIFIED),  # no proof → not green
        ({"value": "passed"}, PUBLISHED_UNVERIFIED),
        ({"value": "weird_unknown"}, PUBLISHED_UNVERIFIED),
        ({"value": "completed", "proof_ran": False}, PUBLISHED_UNVERIFIED),
        ({"value": "completed", "proof": {"status": "passed"}, "proof_ran": True}, VERIFIED),
        ({"value": "completed", "proof": {"status": "skipped"}, "proof_ran": True}, PROOF_INCONCLUSIVE),
        (
            {"value": "completed", "proof": {"status": "unverifiable"}, "proof_ran": True},
            PROOF_INCONCLUSIVE,
        ),
        ({"value": "completed", "proof": {"status": "failed"}, "proof_ran": True}, PROOF_FAILED),
        ({"value": "completed", "verifying": True}, VERIFYING),
        ({"value": "completed", "rolled_back": True}, ROLLED_BACK),
        ({"value": "PROOF_FAILED_ROLLED_BACK", "rolled_back": True}, ROLLED_BACK),
        ({"value": "deploying"}, DEPLOYING),
        ({"value": "failed"}, PROOF_FAILED),
    ],
)
def test_normalize_verification_status(kwargs, expected):
    value = kwargs.pop("value")
    assert normalize_verification_status(value, **kwargs) == expected


def test_unknown_status_never_verified():
    assert normalize_verification_status("mystery") != VERIFIED
    assert normalize_verification_status("mystery") == PUBLISHED_UNVERIFIED


def test_orchestrator_helper_publish_without_proof():
    assert (
        resolve_orchestrator_verification_status(
            heal_status="completed",
            proof=None,
            proof_ran=False,
        )
        == PUBLISHED_UNVERIFIED
    )


def test_orchestrator_helper_proof_pass():
    assert (
        resolve_orchestrator_verification_status(
            heal_status="completed",
            proof={"status": "passed"},
            proof_ran=True,
        )
        == VERIFIED
    )
