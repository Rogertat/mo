from __future__ import annotations

from core.audit.benchmarking import (
    BenchmarkEnvironment,
    BenchmarkShape,
    build_benchmark_metrics,
    build_benchmark_run,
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
