"""Unit tests for ``services.runtime_proof_runner`` (Dynamic Fix Guide §VERIFY-SPEC)."""

from __future__ import annotations

import asyncio

import pytest

from core.proof.runner import RuntimeProofRunner


def _row(key="cta", **overrides) -> dict:
    base = {"row_key": f"row::{key}", "interaction_filter_key": key, "scenario_id": "cta_1"}
    base.update(overrides)
    return base


@pytest.mark.asyncio
async def test_pass_when_event_match_and_correlation_seen():
    runner = RuntimeProofRunner()
    rows = [_row()]
    rows[0].update(
        _attempt_0_event_match=True, _attempt_0_correlation=True,
        _attempt_1_event_match=True, _attempt_1_correlation=True,
        _attempt_2_event_match=True, _attempt_2_correlation=True,
    )
    report = await runner.run(rows, url="u", correlation_id="cid")
    assert report.rows[0].status == "PASS"
    assert report.rows[0].passed_attempts == 3
    assert report.summary() == {"PASS": 1, "FAIL": 0, "LOW_CONFIDENCE": 0, "REGRESSION": 0}


@pytest.mark.asyncio
async def test_low_confidence_when_event_match_without_correlation():
    runner = RuntimeProofRunner()
    rows = [_row()]
    rows[0].update(
        _attempt_0_event_match=True, _attempt_0_correlation=False,
        _attempt_1_event_match=True, _attempt_1_correlation=False,
        _attempt_2_event_match=True, _attempt_2_correlation=False,
    )
    report = await runner.run(rows, url="u", correlation_id="cid")
    assert report.rows[0].status == "LOW_CONFIDENCE"
    assert "correlation" in report.rows[0].note.lower()


@pytest.mark.asyncio
async def test_fail_when_no_event_match():
    runner = RuntimeProofRunner()
    rows = [_row()]
    # No _attempt_*_event_match flags -> all attempts fail
    rows[0].update(
        _attempt_0_event_match=False, _attempt_0_correlation=False,
        _attempt_1_event_match=False, _attempt_1_correlation=False,
        _attempt_2_event_match=False, _attempt_2_correlation=False,
    )
    report = await runner.run(rows, url="u", correlation_id="cid")
    assert report.rows[0].status == "FAIL"
    assert report.rows[0].passed_attempts == 0


@pytest.mark.asyncio
async def test_pass_listen_mode_without_correlation():
    """Site-observed listen rows verify on beacon match; correlation is inject-only."""
    seen = []

    async def driver(row):
        seen.append(row.get("trigger_mode"))
        return {
            "beacon_count": 1,
            "matched_event_name": True,
            "has_correlation_id": False,
        }

    runner = RuntimeProofRunner(default_max_attempts=2, default_retry_delay_s=0)
    rows = [_row(key="dropdown", trigger_mode="listen")]
    report = await runner.run(
        rows,
        url="https://example.com",
        correlation_id="cid-listen",
        driver=driver,
    )
    assert report.rows[0].status == "PASS"
    assert seen == ["listen", "listen"]


@pytest.mark.asyncio
async def test_pass_adobe_page_view_audit_without_correlation():
    """Tag Presence page-view proof passes on RSID + PageName, not correlation eVar."""

    async def driver(row):
        return {
            "beacon_count": 1,
            "matched_event_name": True,
            "has_correlation_id": False,
            "page_view_audit_pass": True,
        }

    runner = RuntimeProofRunner(default_max_attempts=2, default_retry_delay_s=0)
    rows = [
        _row(
            key="page_load",
            scenario_id="adobe_page_view",
            interaction_filter_key="page_load",
            proof_evidence_mode="page_view_audit",
            trigger_mode="listen",
        )
    ]
    report = await runner.run(
        rows,
        url="https://example.com/about.html",
        correlation_id="cid-page-view",
        driver=driver,
    )
    assert report.rows[0].status == "PASS"


@pytest.mark.asyncio
async def test_fail_adobe_page_view_audit_when_pagename_missing():
    async def driver(_row):
        return {
            "beacon_count": 1,
            "matched_event_name": False,
            "has_correlation_id": False,
            "page_view_audit_pass": False,
        }

    runner = RuntimeProofRunner(default_max_attempts=2, default_retry_delay_s=0)
    rows = [_row(key="page_load", scenario_id="adobe_page_view", trigger_mode="listen")]
    report = await runner.run(
        rows,
        url="https://example.com/about.html",
        correlation_id="cid-page-view",
        driver=driver,
    )
    assert report.rows[0].status == "FAIL"
    assert "PageName" in report.rows[0].note


@pytest.mark.asyncio
async def test_real_driver_invoke_with_correlation_id():
    """Driver is invoked ``max_attempts`` times per row; correlation_id
    MUST be present on every invocation."""
    seen = []

    async def driver(row):
        seen.append((row["interaction_filter_key"], row["_correlation_id"], row["_attempt"]))
        return {
            "beacon_count": 2,
            "matched_event_name": True,
            "has_correlation_id": True,
        }

    runner = RuntimeProofRunner(default_max_attempts=2)
    rows = [_row(), _row("hover_dropdown")]
    report = await runner.run(rows, url="u", correlation_id="cid-real", driver=driver)
    # 2 rows × 2 attempts each = 4 driver invocations.
    assert len(seen) == 4
    for key, cid, _attempt in seen:
        assert cid == "cid-real"
        assert key in {"cta", "hover_dropdown"}
    assert all(r.status == "PASS" for r in report.rows)


@pytest.mark.asyncio
async def test_negative_control_detects_bleed():
    async def driver(row):
        if row.get("_control") and row["interaction_filter_key"] == "cta":
            return {"control_fired": True, "interaction_filter_key": "cta"}
        return {"control_fired": False}

    runner = RuntimeProofRunner()
    report = await runner.run_negative_control([_row()], url="u", correlation_id="c", driver=driver)
    assert report.ok is False
    assert "cta" in report.bleed_filters
