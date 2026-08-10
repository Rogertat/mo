"""Phase 3 — RollbackScope surgical default; empty scope must not expand."""

from __future__ import annotations

from typing import Any, Dict
from unittest.mock import MagicMock

import pytest

from core.platform.ids import PLATFORM_LAUNCH
from core.proof.contracts import AttemptPolicy, ProofRequest
from core.rollback.scope import RollbackScope


def test_rollback_scope_from_proof_request_is_surgical():
    req = ProofRequest(
        implementation_id="impl_1",
        config_id=10,
        project_id=1,
        platform=PLATFORM_LAUNCH,
        heal_url="https://example.com",
        expected_contract={"event_names": ["select_content"]},
        scenario_ids=["cta_1"],
        row_keys=["row-1"],
        attempt_policy=AttemptPolicy(max_attempts=1),
    )
    scope = RollbackScope.from_proof_request(req, db=object(), full_rollback=False)
    assert scope.full_rollback is False
    assert scope.include_base is False
    assert scope.scenario_ids == ["cta_1"]
    assert scope.row_keys == ["row-1"]
    assert scope.event_names == ["select_content"]
    assert scope.validate_for_auto_rollback() is None


def test_empty_surgical_scope_is_invalid_for_auto_rollback():
    scope = RollbackScope(
        config_id=1,
        project_id=1,
        implementation_id="impl",
        full_rollback=False,
        include_base=False,
        db=object(),
    )
    assert scope.validate_for_auto_rollback() == "empty_rollback_scope"


def test_full_rollback_flag_forces_include_base():
    scope = RollbackScope(
        config_id=1,
        project_id=1,
        implementation_id="impl",
        full_rollback=True,
        include_base=False,
        db=object(),
    )
    assert scope.include_base is True
    assert scope.validate_for_auto_rollback() is None


@pytest.mark.asyncio
async def test_execute_adobe_rollback_empty_scope_skips_when_full_rollback_false(
    monkeypatch,
):
    from core.platform.launch import rollback as launch_rollback

    manifest = {
        "implementation_id": "adobe_impl_empty",
        "heal_context": {"scenario_ids": []},
        "created": {"rules": [{"id": "RL1", "name": "Global"}], "data_elements": []},
        "updated": {"rules": [], "data_elements": []},
    }
    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: MagicMock(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="adobe_impl_empty",
        config_id=1,
        project_id=1,
        scenario_ids=[],
        include_base=False,
        full_rollback=False,
    )
    assert result.get("skipped") is True
    assert result.get("reason") == "empty_rollback_scope"
    assert result.get("success") is False


@pytest.mark.asyncio
async def test_execute_adobe_rollback_legacy_empty_still_includes_base(monkeypatch):
    """full_rollback=None keeps operator full-undo inference."""
    from core.platform.launch import rollback as launch_rollback

    filtered: Dict[str, Any] = {}

    def fake_filter(manifest, *, scenario_ids, include_base):
        filtered["include_base"] = include_base
        filtered["scenario_ids"] = scenario_ids
        return {
            "created": {"rules": [], "data_elements": []},
            "updated": {"rules": [], "data_elements": []},
            "heal_context": {},
        }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: MagicMock(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (
            {
                "implementation_id": "adobe_impl_legacy",
                "heal_context": {},
                "created": {"rules": [{"id": "RL1"}], "data_elements": []},
                "updated": {"rules": [], "data_elements": []},
            },
            {},
        ),
    )
    monkeypatch.setattr(launch_rollback, "filter_manifest_for_rollback", fake_filter)

    # Short-circuit after scope resolution: raise once include_base decided.
    class _Stop(Exception):
        pass

    def _stop(*_a, **_k):
        raise _Stop()

    monkeypatch.setattr(launch_rollback, "as_nested_buckets", _stop)

    with pytest.raises(_Stop):
        await launch_rollback.execute_adobe_rollback(
            MagicMock(),
            implementation_id="adobe_impl_legacy",
            config_id=1,
            project_id=1,
            scenario_ids=[],
            include_base=False,
            full_rollback=None,
        )
    assert filtered["include_base"] is True
