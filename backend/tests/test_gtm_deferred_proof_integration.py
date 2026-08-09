"""Release 5C — GTM deferred proof wiring integration tests."""

from __future__ import annotations

from core.heal.verification_status import VERIFYING
from core.platform.gtm.heal_executor import GtmHealExecutor
from core.proof.adapters import build_gtm_proof_request, maybe_schedule_deferred_gtm_proof


def test_gtm_deferred_proof_policy_requires_request_and_flags(monkeypatch):
    from core.heal.gtm import proof_policy

    monkeypatch.setattr(proof_policy, "env_heal_proof_enabled", lambda: True)
    monkeypatch.setattr(proof_policy, "env_gtm_heal_proof_enabled", lambda: True)

    assert proof_policy.gtm_deferred_proof_enabled(proof_requested=False) is False
    assert proof_policy.gtm_deferred_proof_enabled(proof_requested=True) is True

    monkeypatch.setattr(proof_policy, "env_gtm_heal_proof_enabled", lambda: False)
    assert proof_policy.gtm_deferred_proof_enabled(proof_requested=True) is False


def test_build_gtm_proof_request_uses_row_source_url_and_events():
    completion = {
        "deploy_manifest": {"event_names": ["page_view", "cta_click"]},
    }
    req = build_gtm_proof_request(
        implementation_id="gtm_impl_1",
        config_id=10,
        project_id=1,
        heal_context={
            "heal_rows": [
                {
                    "source_url": "https://example.com/products",
                    "expected_contract": {"datalayer_event_name": "cta_click"},
                }
            ],
            "row_keys": ["r1"],
        },
        completion=completion,
    )
    assert req.heal_url == "https://example.com/products"
    assert req.platform == "gtm"
    assert "cta_click" in req.expected_contract["expected_events"]


def test_maybe_schedule_deferred_gtm_proof_enqueues(monkeypatch):
    scheduled: list = []

    monkeypatch.setattr(
        "core.proof.adapters.mark_verifying",
        lambda request, store=None: {"verification_status": VERIFYING},
    )
    monkeypatch.setattr(
        "core.proof.adapters.schedule_proof",
        lambda request, **kwargs: scheduled.append(request.heal_url) or "job_gtm",
    )
    monkeypatch.setattr(
        "core.heal.gtm.proof_policy.gtm_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )
    monkeypatch.setattr(
        "env_defaults.env_heal_proof_rollback_on_fail",
        lambda: False,
    )

    job_id = maybe_schedule_deferred_gtm_proof(
        implementation_id="gtm_impl_1",
        config_id=10,
        project_id=1,
        heal_context={"proof_requested": True, "row_keys": ["r1"]},
        completion={
            "deploy_manifest": {"event_names": ["page_view"]},
            "heal_url": "https://example.com/",
        },
    )
    assert job_id == "job_gtm"
    assert scheduled == ["https://example.com/"]


def test_gtm_executor_schedules_deferred_proof_after_publish(monkeypatch):
    calls = {"schedule": 0}

    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._execute_gtm_implementation_with_db_update",
        lambda *a, **k: "completed",
    )
    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._persist_gtm_completion_details",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "core.heal.gtm.proof_policy.gtm_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )

    def _schedule(**kwargs):
        calls["schedule"] += 1
        return "job_deferred_gtm"

    monkeypatch.setattr(
        "core.proof.adapters.maybe_schedule_deferred_gtm_proof",
        _schedule,
    )

    def _load_context(config_id, heal_context):
        if calls["schedule"]:
            return {
                "verification_status": VERIFYING,
                "deploy_manifest": {"event_names": ["cta_click"]},
                "heal_url": "https://example.com/cta",
            }
        return {
            "deploy_manifest": {"event_names": ["cta_click"]},
            "heal_url": "https://example.com/cta",
        }

    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._load_gtm_proof_context",
        _load_context,
    )

    result = GtmHealExecutor().execute(
        [{"row_key": "r1", "source_url": "https://example.com/cta"}],
        {
            "config_id": 42,
            "implementation_id": "gtm_impl_42",
            "project_id": 7,
            "heal_context": {
                "proof_requested": True,
                "heal_rows": [{"source_url": "https://example.com/cta"}],
            },
            "skip_proof": True,
        },
    )

    assert calls["schedule"] == 1
    assert result["proof_job_id"] == "job_deferred_gtm"
    assert result["verification_status"] == "VERIFYING"
    assert result["manifest"]["status"] == "verifying"


def test_gtm_executor_skips_deferred_when_proof_not_requested(monkeypatch):
    calls = {"schedule": 0}

    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._execute_gtm_implementation_with_db_update",
        lambda *a, **k: "completed",
    )
    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._persist_gtm_completion_details",
        lambda *a, **k: None,
    )

    def _schedule(**kwargs):
        calls["schedule"] += 1
        return "job_deferred_gtm"

    monkeypatch.setattr(
        "core.proof.adapters.maybe_schedule_deferred_gtm_proof",
        _schedule,
    )
    monkeypatch.setattr(
        "core.platform.gtm.heal_executor._load_gtm_proof_context",
        lambda config_id, heal_context: {"deploy_manifest": {}},
    )

    result = GtmHealExecutor().execute(
        [],
        {
            "config_id": 42,
            "implementation_id": "gtm_impl_42",
            "project_id": 7,
            "heal_context": {},
            "skip_proof": True,
        },
    )

    assert calls["schedule"] == 0
    assert "proof_job_id" not in result
    assert result["manifest"]["status"] == "published_unverified"
