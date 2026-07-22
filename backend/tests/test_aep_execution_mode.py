"""Release 8 — canonical AEP live/simulated execution mode."""

from __future__ import annotations

import pytest

from core.platform.aep_websdk.aep_client import MockAEPClient
from core.platform.aep_websdk.execution_mode import (
    LIVE,
    SIMULATED,
    STRICT_LIVE_BINDING_ERROR,
    assert_live_binding_allowed,
    heal_requires_live_platform_binding,
    live_binding_blocked_reason,
    resolve_execution_mode,
)


class _FakeLiveAEPClient:
    mode = "live"
    is_mock = False


def test_resolve_execution_mode_live_when_both_clients_real():
    assert resolve_execution_mode(aep_client=_FakeLiveAEPClient(), tags_client=_FakeLiveAEPClient()) == LIVE


def test_resolve_execution_mode_simulated_when_aep_mock():
    assert resolve_execution_mode(aep_client=MockAEPClient(), tags_client=_FakeLiveAEPClient()) == SIMULATED


def test_heal_requires_live_platform_binding_only_for_real_datastream_and_dataset():
    assert heal_requires_live_platform_binding(
        datastream_id="mock-datastream-0000-0000-0000",
        dataset_id="ds1",
    ) is False
    assert heal_requires_live_platform_binding(
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="",
    ) is False
    assert heal_requires_live_platform_binding(
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="dataset-abc",
    ) is True


def test_assert_live_binding_allowed_blocks_mock_on_real_datastream():
    with pytest.raises(ValueError, match="simulated"):
        assert_live_binding_allowed(
            aep_client=MockAEPClient(),
            datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
            dataset_id="dataset-abc",
        )


def test_live_binding_blocked_reason_returns_actionable_message():
    reason = live_binding_blocked_reason(
        aep_client=MockAEPClient(),
        datastream_id="c015ad57-f769-4bbc-9583-073cc37a05a4",
        dataset_id="dataset-abc",
    )
    assert reason == STRICT_LIVE_BINDING_ERROR


def test_simulated_proof_never_becomes_verified():
    from core.heal.verification_status import VERIFIED, PUBLISHED_UNVERIFIED, normalize_verification_status

    status = normalize_verification_status(
        "verified",
        proof={"status": "passed", "all_pass": True},
        proof_ran=True,
        simulated_execution=True,
    )
    assert status == PUBLISHED_UNVERIFIED
    assert status != VERIFIED
