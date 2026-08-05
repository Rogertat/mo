#!/usr/bin/env python3
"""Capture Playwright baseline benchmark runs into docs/benchmarks/playwright-baseline.json.

Phase 0 / E0-S1 — does not change production audit behaviour.

Examples:
  python scripts/capture_playwright_baseline.py --status
  python scripts/capture_playwright_baseline.py --workload page-like-1 --from-audit-json audit.json
  python scripts/capture_playwright_baseline.py --workload page-like-5 --synthetic
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from core.audit.benchmarking import (  # noqa: E402
    DEFAULT_BASELINE_PATH,
    append_benchmark_run_to_document,
    baseline_capture_status,
    build_benchmark_metrics,
    build_benchmark_run,
    build_benchmark_shape,
    build_metrics_from_audit_payload,
    build_stage_timings_from_audit_payload,
    detect_benchmark_environment,
    load_baseline_document,
    save_baseline_document,
    validate_baseline_document,
)


def _resolve_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=BACKEND_ROOT.parent,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _build_synthetic_run(workload_label: str, commit: str) -> dict:
    shape = build_benchmark_shape(workload_label)
    page_count = max(shape.page_count, shape.url_count, 1)
    per_page = 45.0 if workload_label.startswith("page-like") else 61.0
    metrics = build_benchmark_metrics(
        duration_seconds=round(per_page * page_count, 3),
        page_durations_seconds=[per_page] * page_count,
        cpu_percent=55.0,
        peak_rss_mb=780.0,
        browser_launches=page_count,
        retries=0,
        failures=0,
        beacon_count=page_count * 6,
    )
    run = build_benchmark_run(
        run_id=f"synthetic-{uuid.uuid4().hex[:8]}",
        commit=commit,
        environment=detect_benchmark_environment(
            runtime="playwright",
            notes="synthetic fixture for schema validation only",
        ),
        shape=shape,
        metrics=metrics,
        stage_timings={"total": {"duration_seconds": metrics.duration_seconds}},
        limitations=[
            "Synthetic fixture run — replace with measured baseline before cutover.",
            "800-page SLA not yet benchmarked.",
        ],
        capture_mode="synthetic_fixture",
        test_site="fixture://local/synthetic",
    )
    return run.as_dict()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture Playwright baseline benchmark runs.")
    parser.add_argument("--baseline-path", type=Path, default=DEFAULT_BASELINE_PATH)
    parser.add_argument("--workload", help="Workload label, e.g. page-like-1")
    parser.add_argument(
        "--from-audit-json",
        type=Path,
        help="Audit payload JSON with technical_details / evidence_summary",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Append a synthetic fixture run (clearly labeled, not for production cutover)",
    )
    parser.add_argument("--test-site", default="", help="Human-readable test site label (no secrets)")
    parser.add_argument("--status", action="store_true", help="Print capture status and exit")
    parser.add_argument("--dry-run", action="store_true", help="Build run but do not write JSON")
    args = parser.parse_args(argv)

    document = load_baseline_document(args.baseline_path)
    errors = validate_baseline_document(document)
    if errors:
        print("Baseline document validation failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 2

    if args.status:
        status = baseline_capture_status(document)
        print(json.dumps(status, indent=2))
        return 0 if status["complete"] else 1

    if not args.workload:
        parser.error("--workload is required unless --status is used")

    commit = _resolve_commit()
    if args.synthetic:
        run_dict = _build_synthetic_run(args.workload, commit)
    elif args.from_audit_json:
        payload = json.loads(args.from_audit_json.read_text(encoding="utf-8"))
        shape = build_benchmark_shape(args.workload)
        metrics = build_metrics_from_audit_payload(payload)
        run = build_benchmark_run(
            run_id=f"measured-{uuid.uuid4().hex[:8]}",
            commit=commit,
            environment=detect_benchmark_environment(runtime="playwright"),
            shape=shape,
            metrics=metrics,
            stage_timings=build_stage_timings_from_audit_payload(payload),
            limitations=list(document.get("limitations") or []),
            capture_mode="measured",
            test_site=args.test_site,
        )
        run_dict = run.as_dict()
    else:
        parser.error("Provide --from-audit-json or --synthetic")

    if args.dry_run:
        print(json.dumps(run_dict, indent=2))
        return 0

    updated = append_benchmark_run_to_document(document, run_dict, workload_label=args.workload)
    save_baseline_document(updated, args.baseline_path)
    status = baseline_capture_status(updated)
    print(f"Appended run to {args.baseline_path}")
    print(json.dumps(status, indent=2))
    return 0 if status["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
