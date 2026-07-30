from __future__ import annotations

import json
from pathlib import Path

from core.audit.benchmarking import (
    BenchmarkEnvironment,
    BenchmarkShape,
    append_benchmark_run_to_document,
    baseline_capture_status,
    build_benchmark_metrics,
    build_benchmark_run,
    build_metrics_from_audit_payload,
    detect_benchmark_environment,
    load_baseline_document,
    save_baseline_document,
    validate_baseline_document,
)


def test_build_benchmark_metrics_computes_percentiles():
    metrics = build_benchmark_metrics(
        duration_seconds=180.5,
        page_durations_seconds=[8.0, 10.0, 12.0, 20.0, 30.0],
        cpu_percent=54.2,
        peak_rss_mb=612.3,
        browser_launches=3,
        retries=1,
        failures=0,
        beacon_count=42,
    )
    assert metrics.duration_seconds == 180.5
    assert metrics.p50_page_seconds == 12.0
    assert metrics.p95_page_seconds >= 20.0
    assert metrics.beacon_count == 42


def test_build_benchmark_run_serializes_expected_shape():
    run = build_benchmark_run(
        run_id="run-1",
        commit="abc123",
        environment=BenchmarkEnvironment(
            os="windows",
            python="3.11",
            browser="chrome-127",
            runtime="playwright",
            notes="local baseline",
        ),
        shape=BenchmarkShape(
            scan_type="page_scan",
            url_count=5,
            page_count=5,
            workload_label="page-like-5",
            interaction_scope=["page_load", "button_click"],
        ),
        metrics=build_benchmark_metrics(
            duration_seconds=300,
            page_durations_seconds=[40, 45, 50],
            cpu_percent=71,
            peak_rss_mb=850,
            browser_launches=5,
            retries=0,
            failures=0,
            beacon_count=18,
        ),
        stage_timings={"total": {"duration_seconds": 300}},
        limitations=["800-page SLA not yet benchmarked"],
    )
    payload = run.as_dict()
    assert payload["run_id"] == "run-1"
    assert payload["environment"]["runtime"] == "playwright"
    assert payload["shape"]["scan_type"] == "page_scan"
    assert payload["metrics"]["browser_launches"] == 5
    assert payload["limitations"] == ["800-page SLA not yet benchmarked"]
    assert payload["capture_mode"] == "measured"


def test_build_metrics_from_audit_payload_uses_workflow_timing():
    metrics = build_metrics_from_audit_payload(
        {
            "technical_details": {
                "workflow_timing": {"total": {"duration_seconds": 120.5}},
                "page_durations": [{"duration_seconds": 40}, {"duration_seconds": 80.5}],
            },
            "evidence_summary": {"failed_pages": 0, "beacon_count": 12},
        }
    )
    assert metrics.duration_seconds == 120.5
    assert metrics.p50_page_seconds == 60.25
    assert metrics.beacon_count == 12


def test_baseline_document_append_and_status(tmp_path: Path):
    baseline_path = tmp_path / "playwright-baseline.json"
    document = {
        "schema_version": "1.0",
        "status": "pending_capture",
        "workloads": [
            {
                "workload_label": "page-like-1",
                "scan_type": "page_scan",
                "url_count": 1,
                "required_runs": 1,
                "runs": [],
            }
        ],
    }
    save_baseline_document(document, baseline_path)
    run = build_benchmark_run(
        run_id="run-a",
        commit="abc",
        environment=detect_benchmark_environment(),
        shape=BenchmarkShape(
            scan_type="page_scan",
            url_count=1,
            page_count=1,
            workload_label="page-like-1",
        ),
        metrics=build_benchmark_metrics(
            duration_seconds=30,
            page_durations_seconds=[30],
            cpu_percent=10,
            peak_rss_mb=100,
            browser_launches=1,
            retries=0,
            failures=0,
            beacon_count=3,
        ),
    )
    updated = append_benchmark_run_to_document(
        load_baseline_document(baseline_path),
        run,
        workload_label="page-like-1",
    )
    save_baseline_document(updated, baseline_path)
    reloaded = load_baseline_document(baseline_path)
    assert len(reloaded["workloads"][0]["runs"]) == 1
    status = baseline_capture_status(reloaded)
    assert status["complete"] is True
    assert validate_baseline_document(reloaded) == []


def test_validate_baseline_document_rejects_invalid_schema():
    errors = validate_baseline_document({"schema_version": "2.0", "workloads": []})
    assert any("schema_version" in item for item in errors)
