"""Phase 9 — incremental weighted scoring parity and live persistence guards."""

from __future__ import annotations

import random
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.orchestrator import ComprehensiveAuditService
from core.audit.scoring import (
    LIVE_PERSIST_FAILURE_LIMIT,
    LiveAuditRunState,
    LivePersistenceFatalError,
    calculate_weighted_health_score,
    finalize_weighted_score,
    new_weighted_accumulator,
    update_weighted_accumulator,
)

_STATUSES = ["PASS", "WARN", "FAIL", "INFO", "ORPHAN"]
_IDS = [
    ("adobe_page_view", "Adobe Page View"),
    ("adobe_launch", "Adobe Launch"),
    ("button_click_tracking", "Button Click"),
    ("form_tracking", "Form Tracking"),
    ("gtm_error_detection", "GTM Error"),
    ("ga4_duplicate_events", "GA4 Duplicates"),
    ("rsid_detection", "RSID Detection"),
]


def _random_scenario(rng: random.Random) -> dict:
    sid, title = rng.choice(_IDS)
    return {
        "scenario_id": sid,
        "scenario_title": title,
        "status": rng.choice(_STATUSES),
        "source_url": f"https://example.com/p/{rng.randint(1, 50)}",
    }


@pytest.mark.unit
def test_incremental_matches_full_recompute():
    """Property: folding batches into the accumulator == full weighted recompute."""
    rng = random.Random(42)
    for _ in range(25):
        batches = [
            [_random_scenario(rng) for _ in range(rng.randint(1, 40))]
            for _ in range(rng.randint(1, 12))
        ]
        all_scenarios = [s for batch in batches for s in batch]

        acc = new_weighted_accumulator()
        for batch in batches:
            update_weighted_accumulator(acc, batch)
        incremental = finalize_weighted_score(acc)
        full = calculate_weighted_health_score(all_scenarios)

        assert incremental["health_score"] == full["health_score"]
        assert set(incremental["category_scores"]) == set(full["category_scores"])
        for cat, expected in full["category_scores"].items():
            got = incremental["category_scores"][cat]
            assert got["total"] == expected["total"]
            assert got["passed"] == expected["passed"]
            assert got["warned"] == expected["warned"]
            assert got["failed"] == expected["failed"]
            assert got["orphaned"] == expected["orphaned"]
            assert got["info"] == expected["info"]
            assert got["scored"] == expected["scored"]
            assert got["counts_toward_score"] == expected["counts_toward_score"]
            assert abs(got["score"] - expected["score"]) < 1e-9


@pytest.mark.unit
def test_url_reentry_subtracts_previous_scenarios():
    state = LiveAuditRunState()
    first = [
        {
            "scenario_id": "adobe_page_view",
            "scenario_title": "Adobe Page View",
            "status": "PASS",
        }
    ]
    second = [
        {
            "scenario_id": "adobe_page_view",
            "scenario_title": "Adobe Page View",
            "status": "FAIL",
        }
    ]
    state.apply_url("https://example.com/a", first, total_urls=2)
    snap = state.apply_url("https://example.com/a", second, total_urls=2)
    assert snap["total_scenarios"] == 1
    assert snap["passed_scenarios"] == 0
    assert snap["failed_scenarios"] == 1
    full = calculate_weighted_health_score(second)
    assert snap["health_score"] == full["health_score"]


@pytest.mark.unit
def test_per_page_update_no_scenario_select():
    """Page completion must not SELECT all AnalyticsPresenceScenarioDB rows."""
    service = ComprehensiveAuditService()
    ComprehensiveAuditService._live_run_states.clear()
    session_id = "phase9-no-select"
    state = service._get_live_run_state(session_id)
    snap = state.apply_url(
        "https://example.com/p1",
        [
            {
                "scenario_id": "adobe_page_view",
                "scenario_title": "Adobe Page View",
                "status": "PASS",
            }
        ],
        total_urls=3,
    )

    audit = SimpleNamespace(
        id=1,
        overall_status="RUNNING",
        evidence_summary={},
        technical_details={},
        health_score=0,
        total_scenarios=0,
        passed_scenarios=0,
        failed_scenarios=0,
        warning_scenarios=0,
    )

    select_targets: list = []

    class _FakeExec:
        def __init__(self, statement):
            self.statement = statement

        def first(self):
            return audit

        def all(self):
            select_targets.append("all")
            return []

    class _FakeQuery:
        def filter(self, *args, **kwargs):
            return self

        def delete(self, synchronize_session=False):
            return 0

    class _FakeSession:
        def exec(self, statement):
            # Record what entity the select targets when possible.
            try:
                cols = getattr(statement, "column_descriptions", None) or []
                for col in cols:
                    entity = col.get("entity")
                    if entity is not None:
                        select_targets.append(getattr(entity, "__name__", str(entity)))
            except Exception:
                select_targets.append(type(statement).__name__)
            return _FakeExec(statement)

        def query(self, model):
            select_targets.append(f"query:{getattr(model, '__name__', model)}")
            return _FakeQuery()

        def add(self, obj):
            return None

        def flush(self):
            return None

        def commit(self):
            return None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch(
        "core.audit.orchestrator.get_db_session", return_value=_FakeSession()
    ), patch.object(
        service, "_url_delete_variants", return_value=["https://example.com/p1"]
    ), patch(
        "sqlalchemy.orm.attributes.flag_modified"
    ):
        service._persist_completed_url_live(
            audit_id=1,
            audit_session_id=session_id,
            source_url="https://example.com/p1",
            new_scenarios=[
                {
                    "scenario_id": "adobe_page_view",
                    "scenario_title": "Adobe Page View",
                    "status": "PASS",
                }
            ],
            total_urls=3,
            audit_type="launch",
            aggregate_snapshot=snap,
        )

    # Must look up the audit row, but never load all scenario rows via .all().
    assert "all" not in select_targets
    assert not any(
        "AnalyticsPresenceScenarioDB" in str(t) and not str(t).startswith("query:")
        for t in select_targets
    )
    ComprehensiveAuditService._clear_live_run_state(session_id)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_three_persistence_failures_fail_audit():
    service = ComprehensiveAuditService()
    ComprehensiveAuditService._live_run_states.clear()
    session_id = "phase9-fail-3"
    mark = MagicMock()

    with patch.object(
        service,
        "_persist_completed_url_live",
        side_effect=RuntimeError("db down"),
    ), patch.object(service, "_mark_audit_failed_persistence", mark), patch.object(
        ComprehensiveAuditService, "cancel_audit"
    ):
        with pytest.raises(LivePersistenceFatalError):
            for i in range(LIVE_PERSIST_FAILURE_LIMIT):
                await service._persist_completed_url_live_async(
                    audit_id=99,
                    audit_session_id=session_id,
                    source_url=f"https://example.com/{i}",
                    new_scenarios=[],
                    total_urls=10,
                    audit_type="launch",
                )

    mark.assert_called_once()
    assert session_id not in ComprehensiveAuditService._live_run_states


@pytest.mark.unit
@pytest.mark.asyncio
async def test_persistence_recovers_after_transient_failures():
    service = ComprehensiveAuditService()
    ComprehensiveAuditService._live_run_states.clear()
    session_id = "phase9-recover"
    calls = {"n": 0}

    def _persist(**kwargs):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise RuntimeError("transient")

    with patch.object(service, "_persist_completed_url_live", side_effect=_persist), patch.object(
        service, "_mark_audit_failed_persistence"
    ) as mark:
        for i in range(3):
            await service._persist_completed_url_live_async(
                audit_id=1,
                audit_session_id=session_id,
                source_url=f"https://example.com/{i}",
                new_scenarios=[],
                total_urls=10,
                audit_type="launch",
            )
        mark.assert_not_called()
        state = ComprehensiveAuditService._live_run_states[session_id]
        assert state.consecutive_persist_failures == 0

    ComprehensiveAuditService._clear_live_run_state(session_id)
