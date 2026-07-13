"""Run the REAL interaction-detection engine against ONE url and print per-interaction results.

System-under-test view (what the product actually reports), for the detection-accuracy campaign.
Pairs with ``backend/tools/audit_oracle.py`` (the independent ground-truth oracle): run both on the
same url and compare — the engine is what ships, the oracle is the reference.

READ-ONLY: it only navigates + interacts with the TARGET site and reads beacons. It imports no
Reactor/Platform writer and touches no Adobe credentials — it cannot deploy or change anything in
Adobe. (Detection ≠ heal.)

Usage (from ``backend/``, foreground):
    & ".\\venv\\Scripts\\python.exe" -u tests\\manual\\run_single_audit.py "https://www.example.com"
    & ".\\venv\\Scripts\\python.exe" -u tests\\manual\\run_single_audit.py "https://www.example.com" --audit-type launch
    ... --audit-type gtm | aep_websdk    (default: aep_websdk)
    ... --json   (also emit a machine-readable <AUDIT_JSON>...</AUDIT_JSON> block)

Ends with os._exit so leaked Playwright/browser-pool threads can't hang the run (see CLAUDE.md).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import traceback

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from core.audit.logger import AuditLogger  # noqa: E402  (real, DB-free logger)

_VALID_AUDIT_TYPES = ("aep_websdk", "launch", "gtm")


def _build_engine(audit_type: str):
    if audit_type == "aep_websdk":
        from core.audit.engines.aep import AepWebSdkAuditEngine

        return AepWebSdkAuditEngine(db=None)
    if audit_type == "gtm":
        from core.audit.engines.gtm import GtmAuditEngine

        return GtmAuditEngine(None)
    from core.audit.engines.launch import LaunchAuditEngine

    return LaunchAuditEngine(None)


def _row_key(scenario: dict) -> str:
    key = scenario.get("interaction_filter_key")
    if key:
        return str(key)
    return "(unclassified/infra)"  # null taxonomy key OR an AEP infrastructure signal


def _print_report(url: str, audit_type: str, result: dict) -> None:
    scenarios = result.get("scenario_results") or []
    print("\n" + "=" * 78, flush=True)
    print(f"URL:         {url}", flush=True)
    print(f"audit_type:  {audit_type}", flush=True)
    print(f"health:      {result.get('health_score')}  ({result.get('overall_status')})", flush=True)
    print(
        f"scenarios:   total={result.get('total_scenarios')} "
        f"pass={result.get('passed_scenarios')} fail={result.get('failed_scenarios')} "
        f"warn={result.get('warning_scenarios')}",
        flush=True,
    )

    # Group by interaction_filter_key so 'is each interaction detected?' is answerable at a glance.
    by_key: dict = {}
    for s in scenarios:
        by_key.setdefault(_row_key(s), []).append(s)

    print("\n--- detection by interaction_filter_key ---", flush=True)
    for key in sorted(by_key):
        rows = by_key[key]
        statuses = [str(r.get("status")) for r in rows]
        verdict = "PASS" if "PASS" in statuses else ("FAIL" if "FAIL" in statuses else statuses[0] if statuses else "?")
        print(f"  [{verdict:4}] {key:24} ({len(rows)} row(s): {', '.join(statuses)})", flush=True)
        for r in rows:
            flag = "  <-- aep_cta_error (Bug E regression!)" if r.get("scenario_id") == "aep_cta_error" else ""
            print(f"          - {r.get('scenario_id')}: {r.get('status')}{flag}", flush=True)

    # Loud flags the campaign cares about.
    if not scenarios:
        print("\n!! NO scenario_results — site likely unreachable / bot-blocked (not a detection bug).", flush=True)
    if any(s.get("scenario_id") == "aep_cta_error" for s in scenarios):
        print("\n!! aep_cta_error present — the AEP click path crashed (Bug E regression).", flush=True)
    if any(s.get("interaction_filter_key") is None and str(s.get("scenario_id", "")).startswith(("cta_interaction", "image_click", "horizontal_scroll", "hover_")) for s in scenarios):
        print("\n!! Unclassified probe-set row(s) — possible key-overwrite (Unclassified guide mode B).", flush=True)


async def _run(url: str, audit_type: str) -> dict:
    logger = AuditLogger(audit_session_id="detection-campaign")
    engine = _build_engine(audit_type)
    return await engine.run_comprehensive_audit(url, logger, audit_session_id=None)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the detection engine on one URL (read-only).")
    parser.add_argument("url")
    parser.add_argument("--audit-type", default="aep_websdk", choices=_VALID_AUDIT_TYPES)
    parser.add_argument("--json", action="store_true", help="also print a machine-readable block")
    args = parser.parse_args()

    try:
        result = asyncio.run(_run(args.url, args.audit_type))
    except Exception:
        print("AUDIT ERROR:", flush=True)
        traceback.print_exc()
        return 1

    _print_report(args.url, args.audit_type, result)

    if args.json:
        compact = {
            "url": args.url,
            "audit_type": args.audit_type,
            "health_score": result.get("health_score"),
            "overall_status": result.get("overall_status"),
            "scenarios": [
                {"scenario_id": s.get("scenario_id"), "status": s.get("status"),
                 "interaction_filter_key": s.get("interaction_filter_key")}
                for s in (result.get("scenario_results") or [])
            ],
        }
        print("\n<AUDIT_JSON>" + json.dumps(compact) + "</AUDIT_JSON>", flush=True)
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)  # leaked browser-pool / Playwright threads must not hang the run
