#!/usr/bin/env python3
"""Capture measured CDP Deep Scan benchmark runs (Phase 7 skeleton).

Does NOT invent SLA numbers or write synthetic acceptance metrics.
When executed with a real audit payload or live capture, appends measured
runs into docs/benchmarks/cdp-deep-scan-{50,200,800}.json.

Examples:
  python scripts/capture_cdp_deep_benchmark.py --status
  python scripts/capture_cdp_deep_benchmark.py --workload cdp-deep-scan-50 --from-audit-json audit.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

BENCHMARK_DIR = REPO_ROOT / "docs" / "benchmarks"
WORKLOAD_FILES = {
    "cdp-deep-scan-50": BENCHMARK_DIR / "cdp-deep-scan-50.json",
    "cdp-deep-scan-200": BENCHMARK_DIR / "cdp-deep-scan-200.json",
    "cdp-deep-scan-800": BENCHMARK_DIR / "cdp-deep-scan-800.json",
}


def _resolve_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _load_doc(path: Path) -> dict:
    if not path.exists():
        return {
            "schema_version": "1.0",
            "status": "awaiting_measured_runs",
            "captured_with": "cdp_deep_scan_runtime",
            "runs": [],
            "limitations": [
                "Skeleton document — append measured runs only; do not invent SLA numbers."
            ],
        }
    return json.loads(path.read_text(encoding="utf-8"))


def _save_doc(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _status() -> int:
    for label, path in WORKLOAD_FILES.items():
        doc = _load_doc(path)
        runs = doc.get("runs") or []
        print(f"{label}: {len(runs)} measured run(s); status={doc.get('status')}")
    return 0


def _append_from_audit(workload: str, audit_path: Path) -> int:
    path = WORKLOAD_FILES.get(workload)
    if path is None:
        print(f"Unknown workload: {workload}", file=sys.stderr)
        return 2
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    # Prefer shared benchmarking helpers when available; otherwise store a minimal measured stub.
    run: dict
    try:
        from core.audit.benchmarking import (  # type: ignore
            build_metrics_from_audit_payload,
            build_benchmark_run,
            detect_benchmark_environment,
            build_benchmark_shape,
        )

        shape = build_benchmark_shape(workload)
        metrics = build_metrics_from_audit_payload(audit)
        run = build_benchmark_run(
            run_id=f"cdp-{uuid.uuid4().hex[:8]}",
            commit=_resolve_commit(),
            environment=detect_benchmark_environment(runtime="cdp_nodriver"),
            shape=shape,
            metrics=metrics,
            stage_timings={},
            limitations=["Measured from audit JSON — verify before Phase 7 exit gate."],
        )
        if hasattr(run, "to_dict"):
            run = run.to_dict()
        elif not isinstance(run, dict):
            run = dict(run)
    except Exception:
        tech = audit.get("technical_details") or {}
        evidence = audit.get("evidence_summary") or {}
        run = {
            "run_id": f"cdp-{uuid.uuid4().hex[:8]}",
            "commit": _resolve_commit(),
            "runtime": "cdp_nodriver",
            "capture_mode": "from_audit_json",
            "workload_label": workload,
            "metrics": {
                "note": "Minimal measured envelope — fill via benchmarking helpers when present.",
                "urls_checked": (evidence.get("coverage_summary") or {}).get("urls_checked"),
                "duration_seconds": tech.get("duration_seconds") or audit.get("duration_seconds"),
            },
            "source_audit_keys": sorted(str(k) for k in audit.keys())[:40],
        }

    doc = _load_doc(path)
    runs = list(doc.get("runs") or [])
    runs.append(run)
    doc["runs"] = runs
    doc["status"] = "has_measured_runs"
    doc["workload_label"] = workload
    _save_doc(path, doc)
    print(f"Appended measured run to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="Show benchmark document status")
    parser.add_argument(
        "--workload",
        choices=sorted(WORKLOAD_FILES.keys()),
        help="Target benchmark document workload label",
    )
    parser.add_argument(
        "--from-audit-json",
        type=Path,
        help="Path to a completed Deep Scan audit JSON (measured only)",
    )
    args = parser.parse_args(argv)

    if args.status:
        return _status()
    if args.from_audit_json and args.workload:
        return _append_from_audit(args.workload, args.from_audit_json)

    parser.print_help()
    print(
        "\nNote: this skeleton refuses to invent synthetic SLA numbers. "
        "Provide --from-audit-json with a real measured audit payload.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
