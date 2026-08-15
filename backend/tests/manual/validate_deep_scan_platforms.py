"""Live Deep Scan validation for Launch / GTM / AEP against xerago reference sites.

Validates (per platform):
  1) CDP BFS discovery fetches same-domain URLs from the entry site
  2) Runtime engine detects presence + interaction beacons correctly

Usage (from backend/, same Python as main.py):
  python -u tests/manual/validate_deep_scan_platforms.py
  python -u tests/manual/validate_deep_scan_platforms.py --skip-discovery
  python -u tests/manual/validate_deep_scan_platforms.py --only launch,gtm
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

# Match running backend CDP settings when .env is not auto-loaded.
os.environ.setdefault("AUDIT_BROWSER_ENGINE", "nodriver")
os.environ.setdefault("AUDIT_DEEP_CDP_DISCOVERY", "true")
os.environ.setdefault("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "12")

from core.audit.logger import AuditLogger  # noqa: E402

# Real-time reference sites provided for validation.
CASES = [
    {
        "label": "launch",
        "audit_type": "launch",
        "url": "https://xerabank.xerago.com/",
        "expected_beacon_hint": "/b/ss/",
        "expected_presence": ("_satellite", "AppMeasurement", "launch"),
    },
    {
        "label": "gtm",
        "audit_type": "gtm",
        "url": "https://xerabank.xerago.com/",
        "expected_beacon_hint": "g/collect",
        "expected_presence": ("dataLayer", "google_tag_manager", "gtag", "GTM"),
    },
    {
        "label": "aep",
        "audit_type": "aep_websdk",
        "url": "https://xerabankaep.xerago.com/",
        "expected_beacon_hint": "/ee/",
        "expected_presence": ("alloy", "aep", "edge", "web sdk"),
    },
]

OUT_DIR = _BACKEND_DIR / "logs" / "deep_scan_validation"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _build_engine(audit_type: str):
    if audit_type == "aep_websdk":
        from core.audit.engines.aep import AepWebSdkAuditEngine

        return AepWebSdkAuditEngine(db=None)
    if audit_type == "gtm":
        from core.audit.engines.gtm import GtmAuditEngine

        return GtmAuditEngine(None)
    from core.audit.engines.launch import LaunchAuditEngine

    return LaunchAuditEngine(None)


def _summarize_scenarios(result: dict) -> Dict[str, Any]:
    scenarios = result.get("scenario_results") or []
    by_key: Dict[str, List[str]] = {}
    for s in scenarios:
        key = s.get("interaction_filter_key") or "(unclassified)"
        by_key.setdefault(str(key), []).append(str(s.get("status")))
    verdicts = {}
    for key, statuses in sorted(by_key.items()):
        if "PASS" in statuses:
            verdicts[key] = "PASS"
        elif "FAIL" in statuses:
            verdicts[key] = "FAIL"
        else:
            verdicts[key] = statuses[0] if statuses else "?"
    return {
        "health_score": result.get("health_score"),
        "overall_status": result.get("overall_status"),
        "total": result.get("total_scenarios"),
        "pass": result.get("passed_scenarios"),
        "fail": result.get("failed_scenarios"),
        "warn": result.get("warning_scenarios"),
        "by_interaction": verdicts,
        "scenario_count": len(scenarios),
    }


def _presence_ok(result: dict, hints: tuple) -> bool:
    blob = json.dumps(result, default=str).lower()
    return any(h.lower() in blob for h in hints)


async def _discover(url: str) -> Dict[str, Any]:
    from core.audit.deep_scan.cdp_bfs_crawler import run_cdp_bfs_discovery
    from core.browser.nodriver_pool import nodriver_enabled

    print(f"\n[discovery] entry={url} nodriver={nodriver_enabled()}", flush=True)
    result = await run_cdp_bfs_discovery(url, max_pages=12)
    urls = list(getattr(result, "urls", None) or [])
    print(
        f"[discovery] found={len(urls)} frontier_empty={getattr(result, 'frontier_empty', None)} "
        f"failed={len(getattr(result, 'failed', {}) or {})}",
        flush=True,
    )
    for u in urls[:15]:
        print(f"  - {u}", flush=True)
    return {
        "entry_url": url,
        "count": len(urls),
        "urls": urls,
        "frontier_empty": getattr(result, "frontier_empty", None),
        "failed": dict(getattr(result, "failed", {}) or {}),
        "meta": result.as_metadata() if hasattr(result, "as_metadata") else {},
    }


async def _audit(case: dict) -> Dict[str, Any]:
    url = case["url"]
    audit_type = case["audit_type"]
    print(f"\n[audit] {case['label']} type={audit_type} url={url}", flush=True)
    logger = AuditLogger(audit_session_id=f"validate-deep-{case['label']}")
    engine = _build_engine(audit_type)
    result = await engine.run_comprehensive_audit(url, logger, audit_session_id=None)
    summary = _summarize_scenarios(result)
    presence = _presence_ok(result, case["expected_presence"])
    beacon_hint = case["expected_beacon_hint"].lower()
    beacon_seen = beacon_hint in json.dumps(result, default=str).lower()
    print(
        f"[audit] {case['label']} health={summary.get('health_score')} "
        f"status={summary.get('overall_status')} scenarios={summary.get('scenario_count')} "
        f"presence_ok={presence} beacon_hint_seen={beacon_seen}",
        flush=True,
    )
    print("--- interactions ---", flush=True)
    for key, verdict in summary.get("by_interaction", {}).items():
        print(f"  [{verdict:4}] {key}", flush=True)
    return {
        "label": case["label"],
        "audit_type": audit_type,
        "url": url,
        "presence_ok": presence,
        "beacon_hint": case["expected_beacon_hint"],
        "beacon_hint_seen": beacon_seen,
        "summary": summary,
        "raw_keys": sorted(
            {
                str(s.get("interaction_filter_key") or "(unclassified)")
                for s in (result.get("scenario_results") or [])
            }
        ),
    }


async def main_async(only: List[str], skip_discovery: bool) -> Dict[str, Any]:
    selected = [c for c in CASES if c["label"] in only]
    report: Dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "cases": [],
        "discovery": [],
    }

    if not skip_discovery:
        seen_hosts = set()
        for case in selected:
            host = case["url"]
            if host in seen_hosts:
                continue
            seen_hosts.add(host)
            try:
                report["discovery"].append(await _discover(host))
            except Exception as exc:
                print(f"[discovery] ERROR {host}: {exc}", flush=True)
                traceback.print_exc()
                report["discovery"].append({"entry_url": host, "error": str(exc)})

    for case in selected:
        try:
            report["cases"].append(await _audit(case))
        except Exception as exc:
            print(f"[audit] ERROR {case['label']}: {exc}", flush=True)
            traceback.print_exc()
            report["cases"].append(
                {
                    "label": case["label"],
                    "url": case["url"],
                    "error": str(exc),
                }
            )

    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="launch,gtm,aep")
    parser.add_argument("--skip-discovery", action="store_true")
    args = parser.parse_args()
    only = [x.strip().lower() for x in args.only.split(",") if x.strip()]

    report = asyncio.run(main_async(only, args.skip_discovery))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = OUT_DIR / f"report_{stamp}.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"\nWROTE {out}", flush=True)

    # Exit non-zero if any selected case errored or produced zero scenarios.
    bad = False
    for case in report.get("cases") or []:
        if case.get("error"):
            bad = True
            continue
        if (case.get("summary") or {}).get("scenario_count", 0) == 0:
            bad = True
        if not case.get("presence_ok"):
            bad = True
    return 1 if bad else 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
