"""Phase 0 — verification status vocabulary lock + heal fixture smoke."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.heal.verification_status import (
    DEPLOYING,
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    PUBLISHED_UNVERIFIED,
    ROLLED_BACK,
    VERIFIED,
    VERIFYING,
    normalize_verification_status,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"

VOCAB = {
    DEPLOYING,
    PUBLISHED_UNVERIFIED,
    VERIFYING,
    VERIFIED,
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    "ROLLBACK_PENDING",
    ROLLED_BACK,
}


@pytest.mark.parametrize(
    "raw,kwargs,expected",
    [
        ("verified", {}, PUBLISHED_UNVERIFIED),  # bare verified without proof
        ("VERIFIED", {"proof_ran": True, "proof": {"status": "verified"}}, VERIFIED),
        ("published_unverified", {}, PUBLISHED_UNVERIFIED),
        ("PUBLISHED_UNVERIFIED", {}, PUBLISHED_UNVERIFIED),
        ("failed", {}, PROOF_FAILED),
        ("PROOF_FAILED", {}, PROOF_FAILED),
        ("inconclusive", {}, PROOF_INCONCLUSIVE),
        ("unverifiable", {}, PROOF_INCONCLUSIVE),
        ("rolled_back", {}, ROLLED_BACK),
        ("verifying", {}, VERIFYING),
        ("deploying", {}, DEPLOYING),
    ],
)
def test_normalize_aliases(raw, kwargs, expected):
    assert normalize_verification_status(raw, **kwargs) == expected


def test_unknown_raw_status_never_maps_to_verified():
    assert normalize_verification_status("mystery_status_xyz") != VERIFIED
    assert normalize_verification_status("") != VERIFIED


@pytest.mark.parametrize(
    "name",
    [
        "launch_heal_manifest_completed.json",
        "gtm_heal_manifest_completed.json",
        "aep_heal_manifest_completed.json",
        "proof_fail_payload.json",
        "proof_pass_payload.json",
        "proof_inconclusive_payload.json",
        "heal_row_click_with_element_context.json",
        "heal_row_click_metric_match_no_context.json",
    ],
)
def test_heal_fixtures_load(name):
    path = FIXTURES / name
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    if "manifest" in name or name.endswith("_completed.json"):
        assert data.get("status") == "published_unverified"
    if name.startswith("proof_"):
        assert "status" in data
    if "element_context" in name:
        assert isinstance(data.get("element_context"), dict)
    if "no_context" in name:
        assert "element_context" not in data
