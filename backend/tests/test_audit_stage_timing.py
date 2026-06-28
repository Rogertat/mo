"""Tests for per-stage audit timing."""

import asyncio

from services.audit_stage_timing import AuditStageTimer, run_optional_stage


def test_audit_stage_timer_records_completed_stage():
    timer = AuditStageTimer()

    async def _work():
        await asyncio.sleep(0.01)
        return {"count": 2}

    result = asyncio.run(timer.run("discovery", _work()))
    assert result == {"count": 2}
    payload = timer.build_payload()
    assert len(payload["stage_timings"]) == 1
    assert payload["stage_timings"][0]["stage"] == "discovery"
    assert payload["stage_timings"][0]["status"] == "completed"
    assert payload["stage_timings"][0]["duration_ms"] >= 0
    assert payload["stage_timings_total_ms"] >= 0


def test_run_optional_stage_skips_when_disabled():
    timer = AuditStageTimer()

    async def _work():
        return "ok"

    result = asyncio.run(run_optional_stage(timer, "cta_tracking", False, _work))
    assert result is None
    assert timer.entries[0]["status"] == "skipped"


def test_any_interaction_audit_enabled_unrestricted():
    from services.audit_interaction_scope import any_interaction_audit_enabled

    assert any_interaction_audit_enabled(None) is True


def test_any_interaction_audit_enabled_scoped_hover_only(monkeypatch):
    from services.audit_interaction_scope import any_interaction_audit_enabled

    monkeypatch.setattr(
        "services.audit_interaction_scope._probe_scope_keys",
        lambda session=None: frozenset({"hover", "click_phone"}),
    )
    monkeypatch.setattr(
        "services.audit_interaction_scope._heavy_cta_scope_keys",
        lambda session=None: frozenset({"cta"}),
    )
    monkeypatch.setattr(
        "services.audit_interaction_scope._scope_keys_for_gate",
        lambda gate, session=None: frozenset(),
    )

    class _Runner:
        is_scoped = True
        interaction_scope = ["hover"]

    assert any_interaction_audit_enabled(_Runner()) is True


def test_any_interaction_audit_enabled_scoped_empty_gates(monkeypatch):
    from services.audit_interaction_scope import any_interaction_audit_enabled

    monkeypatch.setattr(
        "services.audit_interaction_scope._probe_scope_keys",
        lambda session=None: frozenset({"hover"}),
    )
    monkeypatch.setattr(
        "services.audit_interaction_scope._heavy_cta_scope_keys",
        lambda session=None: frozenset({"cta"}),
    )
    monkeypatch.setattr(
        "services.audit_interaction_scope._scope_keys_for_gate",
        lambda gate, session=None: frozenset(),
    )

    class _Runner:
        is_scoped = True
        interaction_scope = ["not_in_any_set"]

    assert any_interaction_audit_enabled(_Runner()) is False
