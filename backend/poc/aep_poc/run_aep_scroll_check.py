"""AEP scroll POC — scroll the page and assert Edge /interact|collect scroll calls.

Checks:
  1) Launch nodriver
  2) Navigate
  3) Perform vertical scrolls
  4) Detect AEP Edge calls with scroll XDM (or any new AEP call after scroll on live sites)

Usage:
  cd backend/poc
  python -m aep_poc.run_aep_scroll_check
  python -m aep_poc.run_aep_scroll_check --url https://xerabankaep.xerago.com/about.html
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aep_poc.aep_detect import classify_aep_event, is_aep_scroll_evidence, is_aep_tracking_url
from aep_poc.hooks import FETCH_KEEPALIVE_HOOK, SENDBEACON_HOOK
from aep_poc.local_fixture_server import start_fixture_server, stop_fixture_server
from aep_poc.network_collector import AepNetworkCollector

OUT_DIR = ROOT / "out"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _install_hooks(tab: Any) -> None:
    from nodriver import cdp

    try:
        await tab.send(
            cdp.page.add_script_to_evaluate_on_new_document(
                source=SENDBEACON_HOOK + "\n" + FETCH_KEEPALIVE_HOOK
            )
        )
    except Exception:
        pass
    try:
        await tab.evaluate(SENDBEACON_HOOK)
        await tab.evaluate(FETCH_KEEPALIVE_HOOK)
    except Exception:
        pass


async def _enable_network(tab: Any, collector: AepNetworkCollector) -> None:
    from nodriver import cdp

    await tab.send(cdp.network.enable())
    tab.add_handler(cdp.network.RequestWillBeSent, collector.on_request_will_be_sent)


async def _drain_hook_capture(tab: Any) -> List[Dict[str, Any]]:
    try:
        raw = await tab.evaluate(
            """
            (() => {
              const items = window.__aepSendBeaconCapture || [];
              return JSON.stringify(items);
            })()
            """
        )
        if isinstance(raw, str):
            data = json.loads(raw)
            return data if isinstance(data, list) else []
    except Exception:
        return []
    return []


async def _scroll_page(tab: Any, *, steps: int, step_px: int, pause_s: float) -> None:
    """Scroll down in steps (nodriver scroll_down when available, else window.scrollBy)."""
    for _ in range(max(1, steps)):
        scrolled = False
        try:
            await tab.scroll_down(step_px)
            scrolled = True
        except Exception:
            pass
        if not scrolled:
            try:
                await tab.evaluate(f"window.scrollBy(0, {int(step_px)});")
            except Exception:
                try:
                    await tab.evaluate(
                        f"window.scrollTo(0, (window.scrollY || 0) + {int(step_px)});"
                    )
                except Exception:
                    pass
        await tab.sleep(pause_s)


def _scroll_hits_from_network(
    collector: AepNetworkCollector,
    *,
    since: float,
    require_scroll_xdm: bool,
) -> List[Any]:
    hits = collector.aep_requests(since=since)
    if not require_scroll_xdm:
        return hits
    scroll_hits = []
    for item in hits:
        payload = item.to_dict()
        if is_aep_scroll_evidence(payload):
            scroll_hits.append(item)
            continue
        # Live sites may send scroll without parseable post_data on CDP — keep raw AEP
        # only when caller disabled strict mode.
    return scroll_hits


def _scroll_hits_from_hooks(
    hooks: List[Dict[str, Any]],
    *,
    since_ms: float,
    require_scroll_xdm: bool,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for raw in hooks:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url") or "")
        if not is_aep_tracking_url(url):
            continue
        if float(raw.get("t") or 0) < since_ms - 500:
            continue
        meta = classify_aep_event(str(raw.get("body") or ""))
        evidence = {
            "url": url,
            "body": raw.get("body") or "",
            "aep_meta": meta,
            "is_aep": True,
        }
        if require_scroll_xdm and not is_aep_scroll_evidence(evidence):
            continue
        out.append({**evidence, "t": raw.get("t")})
    return out


async def run_scroll_checks(
    *,
    target_url: str,
    wait_s: float,
    headless: bool,
    steps: int,
    step_px: int,
    pause_s: float,
    require_scroll_xdm: bool,
) -> Dict[str, Any]:
    import nodriver as uc

    collector = AepNetworkCollector()
    report: Dict[str, Any] = {
        "started_at": _now_iso(),
        "target_url": target_url,
        "engine": "nodriver+cdp",
        "checks": {},
        "aep_requests": [],
        "scroll_evidence": [],
        "pass": False,
    }

    browser = None
    try:
        browser = await uc.start(headless=headless)
        tab = await browser.get("about:blank")
        await _enable_network(tab, collector)
        await _install_hooks(tab)
        report["checks"]["launch"] = {"pass": True, "detail": "nodriver started"}

        collector.clear()
        await tab.get(target_url)
        await tab.sleep(1.5)
        await _install_hooks(tab)

        scroll_started = time.time()
        await _scroll_page(tab, steps=steps, step_px=step_px, pause_s=pause_s)
        await tab.sleep(max(1.0, wait_s * 0.25))

        # Wait for late beacons after last scroll step.
        deadline = time.time() + wait_s
        network_hits: List[Any] = []
        while time.time() < deadline:
            network_hits = _scroll_hits_from_network(
                collector, since=scroll_started, require_scroll_xdm=require_scroll_xdm
            )
            if network_hits:
                break
            await asyncio.sleep(0.25)

        hooks = await _drain_hook_capture(tab)
        hook_hits = _scroll_hits_from_hooks(
            hooks,
            since_ms=scroll_started * 1000,
            require_scroll_xdm=require_scroll_xdm,
        )

        # Live-site fallback: any new AEP Edge call after scroll counts unless strict XDM required.
        if not network_hits and not hook_hits and not require_scroll_xdm:
            network_hits = collector.aep_requests(since=scroll_started)

        evidence = [r.to_dict() for r in network_hits] + hook_hits
        report["scroll_evidence"] = evidence
        report["aep_requests"] = [r.to_dict() for r in collector.aep_requests()]

        ok = len(evidence) > 0
        report["checks"]["scroll_triggers_aep"] = {
            "pass": ok,
            "network_count": len(network_hits),
            "hook_count": len(hook_hits),
            "require_scroll_xdm": require_scroll_xdm,
            "urls": [str(e.get("url") or "") for e in evidence],
            "event_types": [
                str((e.get("aep_meta") or {}).get("event_type") or "") for e in evidence
            ],
            "detail": (
                "Scroll produced AEP Edge evidence"
                if ok
                else (
                    "No AEP scroll XDM after scroll"
                    if require_scroll_xdm
                    else "No AEP Edge call after scroll"
                )
            ),
        }
        report["pass"] = bool(report["checks"]["launch"]["pass"] and ok)
        report["finished_at"] = _now_iso()
        return report
    finally:
        if browser is not None:
            try:
                await asyncio.sleep(0.3)
                browser.stop()
                await asyncio.sleep(0.2)
            except Exception:
                pass


def _write_report(report: Dict[str, Any]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = OUT_DIR / f"aep_scroll_poc_report_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    latest = OUT_DIR / "aep_scroll_poc_report_latest.json"
    latest.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def _print_summary(report: Dict[str, Any], report_path: Path) -> None:
    print("\n=== AEP nodriver/CDP SCROLL POC ===")
    print(f"URL: {report.get('target_url')}")
    print(f"Overall: {'PASS' if report.get('pass') else 'FAIL'}")
    for name, check in (report.get("checks") or {}).items():
        status = "PASS" if check.get("pass") else "FAIL"
        print(f"  [{status}] {name}: {check.get('detail')}")
        urls = check.get("urls") or []
        if urls:
            print(f"         urls: {urls[:5]}")
        ets = [e for e in (check.get("event_types") or []) if e]
        if ets:
            print(f"         eventTypes: {ets[:5]}")
    print(f"Report: {report_path}")
    print("==================================\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AEP scroll nodriver/CDP POC")
    parser.add_argument(
        "--url",
        default="",
        help="Live URL. Default: local scroll fixture (/scroll)",
    )
    parser.add_argument("--wait", type=float, default=10.0, help="Seconds to wait for scroll beacons")
    parser.add_argument("--steps", type=int, default=8, help="Number of scroll steps")
    parser.add_argument("--step-px", type=int, default=500, help="Pixels per scroll step")
    parser.add_argument("--pause", type=float, default=0.45, help="Pause between scroll steps")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument(
        "--any-aep",
        action="store_true",
        help="Live sites: PASS on any new AEP Edge call after scroll (not only scroll XDM)",
    )
    args = parser.parse_args(argv)

    server = None
    target = str(args.url or "").strip()
    # Fixture always emits scroll XDM. Live: default strict scroll XDM; use --any-aep
    # when the site may only fire a generic Edge call on scroll.
    require_scroll_xdm = not bool(args.any_aep)

    try:
        if not target:
            server, target = start_fixture_server(port=args.port, page="scroll")
            require_scroll_xdm = True
            print(f"Local AEP scroll fixture: {target}")

        report = asyncio.run(
            run_scroll_checks(
                target_url=target,
                wait_s=args.wait,
                headless=bool(args.headless),
                steps=args.steps,
                step_px=args.step_px,
                pause_s=args.pause,
                require_scroll_xdm=require_scroll_xdm,
            )
        )
        report_path = _write_report(report)
        _print_summary(report, report_path)
        return 0 if report.get("pass") else 1
    except ModuleNotFoundError as exc:
        if "nodriver" in str(exc):
            print(
                "nodriver is not installed. From backend/poc/: "
                "python -m pip install -r requirements.txt"
            )
            return 2
        raise
    finally:
        stop_fixture_server(server)


if __name__ == "__main__":
    raise SystemExit(main())
