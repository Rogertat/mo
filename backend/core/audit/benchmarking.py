"""Benchmark schema helpers for Phase 0 baseline capture."""

from __future__ import annotations

import json
import platform
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence


def _percentile(values: Sequence[float], pct: float) -> float:
    points = sorted(float(v) for v in values if v is not None)
    if not points:
        return 0.0
    if len(points) == 1:
        return round(points[0], 3)
    rank = max(0.0, min(1.0, float(pct))) * (len(points) - 1)
    lower = int(rank)
    upper = min(len(points) - 1, lower + 1)
    weight = rank - lower
    return round(points[lower] + (points[upper] - points[lower]) * weight, 3)


@dataclass(frozen=True)
class BenchmarkEnvironment:
    os: str
    python: str
    browser: str
    runtime: str
    notes: str = ""


@dataclass(frozen=True)
class BenchmarkShape:
    scan_type: str
    url_count: int
    page_count: int
    workload_label: str
    interaction_scope: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class BenchmarkMetrics:
    duration_seconds: float
    p50_page_seconds: float
    p95_page_seconds: float
    cpu_percent: float
    peak_rss_mb: float
    browser_launches: int
    retries: int
    failures: int
    beacon_count: int


@dataclass(frozen=True)
class BenchmarkRun:
    run_id: str
    commit: str
    environment: BenchmarkEnvironment
    shape: BenchmarkShape
    metrics: BenchmarkMetrics
    stage_timings: Dict[str, Any] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=list)
    capture_mode: str = "measured"
    captured_at: str = ""
    test_site: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_benchmark_metrics(
    *,
    duration_seconds: float,
    page_durations_seconds: Iterable[float],
    cpu_percent: float,
    peak_rss_mb: float,
    browser_launches: int,
    retries: int,
    failures: int,
    beacon_count: int,
) -> BenchmarkMetrics:
    points = [float(v) for v in page_durations_seconds]
    return BenchmarkMetrics(
        duration_seconds=round(float(duration_seconds), 3),
        p50_page_seconds=round(float(median(points)), 3) if points else 0.0,
        p95_page_seconds=_percentile(points, 0.95),
        cpu_percent=round(float(cpu_percent), 3),
        peak_rss_mb=round(float(peak_rss_mb), 3),
        browser_launches=int(browser_launches),
        retries=int(retries),
        failures=int(failures),
        beacon_count=int(beacon_count),
    )


def build_benchmark_run(
    *,
    run_id: str,
    commit: str,
    environment: BenchmarkEnvironment,
    shape: BenchmarkShape,
    metrics: BenchmarkMetrics,
    stage_timings: Optional[Dict[str, Any]] = None,
    limitations: Optional[List[str]] = None,
    capture_mode: str = "measured",
    captured_at: Optional[str] = None,
    test_site: str = "",
) -> BenchmarkRun:
    return BenchmarkRun(
        run_id=str(run_id),
        commit=str(commit),
        environment=environment,
        shape=shape,
        metrics=metrics,
        stage_timings=dict(stage_timings or {}),
        limitations=list(limitations or []),
        capture_mode=str(capture_mode or "measured"),
        captured_at=captured_at or _utc_now_iso(),
        test_site=str(test_site or ""),
    )


DEFAULT_BASELINE_PATH = Path(__file__).resolve().parents[3] / "docs" / "benchmarks" / "playwright-baseline.json"

DEFAULT_WORKLOADS: Dict[str, Dict[str, Any]] = {
    "page-like-1": {
        "scan_type": "page_scan",
        "url_count": 1,
        "page_count": 1,
        "required_runs": 3,
    },
    "page-like-5": {
        "scan_type": "page_scan",
        "url_count": 5,
        "page_count": 5,
        "required_runs": 3,
    },
    "presence-10-pages": {
        "scan_type": "deep_scan",
        "url_count": 0,
        "page_count": 10,
        "required_runs": 3,
    },
    "presence-50-pages": {
        "scan_type": "deep_scan",
        "url_count": 0,
        "page_count": 50,
        "required_runs": 3,
    },
    "tag-scan-parser-throughput": {
        "scan_type": "tag_scan",
        "url_count": 1,
        "page_count": 0,
        "required_runs": 3,
        "notes": "Fixture-size and parser-throughput target only.",
    },
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def detect_benchmark_environment(*, runtime: str = "playwright", notes: str = "") -> BenchmarkEnvironment:
    return BenchmarkEnvironment(
        os=f"{platform.system()} {platform.release()} ({platform.machine()})",
        python=f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        browser="chrome-playwright",
        runtime=runtime,
        notes=notes,
    )


def build_benchmark_shape(workload_label: str) -> BenchmarkShape:
    spec = DEFAULT_WORKLOADS.get(workload_label)
    if spec is None:
        raise ValueError(f"Unknown workload_label: {workload_label}")
    return BenchmarkShape(
        scan_type=str(spec["scan_type"]),
        url_count=int(spec.get("url_count") or 0),
        page_count=int(spec.get("page_count") or 0),
        workload_label=workload_label,
    )


def build_metrics_from_audit_payload(payload: Mapping[str, Any]) -> BenchmarkMetrics:
    """Extract benchmark metrics from audit technical_details / evidence_summary."""
    technical = dict(payload.get("technical_details") or {})
    evidence = dict(payload.get("evidence_summary") or {})
    workflow = dict(technical.get("workflow_timing") or evidence.get("workflow_timing") or {})
    total = dict(workflow.get("total") or {})
    duration_seconds = float(
        total.get("duration_seconds")
        or evidence.get("scanning_time_seconds")
        or technical.get("total_duration_seconds")
        or 0.0
    )
    page_durations: List[float] = []
    for entry in technical.get("page_durations") or []:
        if isinstance(entry, dict) and entry.get("duration_seconds") is not None:
            page_durations.append(float(entry["duration_seconds"]))
    if not page_durations and duration_seconds > 0:
        pages = int(evidence.get("total_pages_scanned") or evidence.get("successfully_analyzed_pages") or 1)
        per_page = duration_seconds / max(pages, 1)
        page_durations = [per_page] * max(pages, 1)

    return build_benchmark_metrics(
        duration_seconds=duration_seconds,
        page_durations_seconds=page_durations,
        cpu_percent=float(technical.get("cpu_percent") or 0.0),
        peak_rss_mb=float(technical.get("peak_rss_mb") or 0.0),
        browser_launches=int(technical.get("browser_launches") or evidence.get("browser_launches") or 0),
        retries=int(technical.get("retries") or evidence.get("retries") or 0),
        failures=int(evidence.get("failed_pages") or len(technical.get("failed_urls") or [])),
        beacon_count=int(evidence.get("beacon_count") or technical.get("beacon_count") or 0),
    )


def build_stage_timings_from_audit_payload(payload: Mapping[str, Any]) -> Dict[str, Any]:
    technical = dict(payload.get("technical_details") or {})
    evidence = dict(payload.get("evidence_summary") or {})
    workflow = dict(technical.get("workflow_timing") or evidence.get("workflow_timing") or {})
    stage_timings = dict(technical.get("stage_timings") or {})
    if workflow:
        stage_timings.setdefault("workflow", workflow)
    return stage_timings


def load_baseline_document(path: Optional[Path] = None) -> Dict[str, Any]:
    target = Path(path) if path is not None else DEFAULT_BASELINE_PATH
    with target.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_baseline_document(document: Mapping[str, Any], path: Optional[Path] = None) -> Path:
    target = Path(path) if path is not None else DEFAULT_BASELINE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)
        handle.write("\n")
    return target


def validate_baseline_document(document: Mapping[str, Any]) -> List[str]:
    errors: List[str] = []
    if document.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")
    workloads = document.get("workloads")
    if not isinstance(workloads, list) or not workloads:
        errors.append("workloads must be a non-empty list")
        return errors
    for workload in workloads:
        label = workload.get("workload_label")
        if not label:
            errors.append("each workload must include workload_label")
            continue
        runs = workload.get("runs")
        if runs is not None and not isinstance(runs, list):
            errors.append(f"{label}: runs must be a list")
    return errors


def baseline_capture_status(document: Mapping[str, Any]) -> Dict[str, Any]:
    workloads = list(document.get("workloads") or [])
    details: List[Dict[str, Any]] = []
    complete = True
    for workload in workloads:
        label = str(workload.get("workload_label") or "")
        required = int(workload.get("required_runs") or 3)
        runs = list(workload.get("runs") or [])
        measured = [
            run for run in runs if str(run.get("capture_mode") or "measured") == "measured"
        ]
        item = {
            "workload_label": label,
            "required_runs": required,
            "captured_runs": len(runs),
            "measured_runs": len(measured),
            "complete": len(measured) >= required,
        }
        if not item["complete"]:
            complete = False
        details.append(item)
    return {
        "status": "captured" if complete else "pending_capture",
        "complete": complete,
        "workloads": details,
    }


def append_benchmark_run_to_document(
    document: Dict[str, Any],
    run: BenchmarkRun | Mapping[str, Any],
    *,
    workload_label: str,
) -> Dict[str, Any]:
    run_dict = run.as_dict() if isinstance(run, BenchmarkRun) else dict(run)
    workloads = list(document.get("workloads") or [])
    updated: List[Dict[str, Any]] = []
    found = False
    for workload in workloads:
        if str(workload.get("workload_label")) != workload_label:
            updated.append(dict(workload))
            continue
        found = True
        runs = list(workload.get("runs") or [])
        runs.append(run_dict)
        workload_copy = dict(workload)
        workload_copy["runs"] = runs
        updated.append(workload_copy)
    if not found:
        spec = DEFAULT_WORKLOADS.get(workload_label, {})
        updated.append(
            {
                "workload_label": workload_label,
                "scan_type": spec.get("scan_type", ""),
                "url_count": spec.get("url_count"),
                "page_count": spec.get("page_count"),
                "required_runs": spec.get("required_runs", 3),
                "runs": [run_dict],
            }
        )
    document = dict(document)
    document["workloads"] = updated
    document["status"] = baseline_capture_status(document)["status"]
    document["last_updated"] = _utc_now_iso()
    return document
