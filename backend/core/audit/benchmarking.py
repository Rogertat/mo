"""Benchmark schema helpers for Phase 0 baseline capture."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence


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
) -> BenchmarkRun:
    return BenchmarkRun(
        run_id=str(run_id),
        commit=str(commit),
        environment=environment,
        shape=shape,
        metrics=metrics,
        stage_timings=dict(stage_timings or {}),
        limitations=list(limitations or []),
    )
