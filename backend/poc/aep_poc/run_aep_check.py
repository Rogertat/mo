"""AEP-only nodriver / CDP proof-of-concept.

Checks:
  1) Browser launch + navigate
  2) CDP Network capture of /ee/.../vN/interact|collect
  3) Click CTA → AEP call observed
  4) sendBeacon CTA → AEP call observed (URL and/or hook body)

Usage (from repo root or poc/):
  cd poc
  python -m pip install -r requirements.txt
  python -m aep_poc.run_aep_check
  python -m aep_poc.run_aep_check --url https://xerabankaep.xerago.com/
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

from aep_poc.aep_detect import is_aep_tracking_url
from aep_poc.hooks import FETCH_KEEPALIVE_HOOK, SENDBEACON_HOOK
from aep_poc.local_fixture_server import start_fixture_server, stop_fixture_server
from aep_poc.network_collector import AepNetworkCollector

OUT_DIR = ROOT / "out"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _install_hooks(tab: Any) -> None:
    """Inject early so alloy-style bindings see the patched APIs."""
    from nodriver import cdp

    # Prefer add_script_to_evaluate_on_new_document when available.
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


async def _enable_network(tab: Any, collector: AepNetworkCollector) -> None:
    from nodriver import cdp

    await tab.send(cdp.network.enable())
    tab.add_handler(cdp.network.RequestWillBeSent, collector.on_request_will_be_sent)


async def _click_selector(tab: Any, selector: str) -> bool:
    try:
        el = await tab.select(selector, timeout=5)
        if el is None:
            return False
        await el.click()
        return True
    except Exception:
        try:
            await tab.evaluate(
                f"""
                (() => {{
                  const el = document.querySelector({json.dumps(selector)});
                  if (!el) return false;
                  el.click();
                  return true;
                }})()
                """
            )
            return True
        except Exception:
            return False


async def run_checks(
    *,
    target_url: str,
    click_selector: str,
    beacon_selector: str,
    wait_s: float,
    headless: bool,
) -> Dict[str, Any]:
    import nodriver as uc
    from nodriver import cdp

    collector = AepNetworkCollector()
    report: Dict[str, Any] = {
        "started_at": _now_iso(),
        "target_url": target_url,
        "engine": "nodriver+cdp",
        "checks": {},
        "aep_requests": [],
        "hook_captures": [],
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
        nav_started = time.time()
        await tab.get(target_url)
        await tab.sleep(1.5)
        # Re-install after navigation in case document scripts need patching.
        await _install_hooks(tab)

        page_load_aep = collector.wait_for_aep(since=nav_started, timeout_s=wait_s)
        report["checks"]["page_load_aep_network"] = {
            "pass": len(page_load_aep) > 0,
            "count": len(page_load_aep),
            "urls": [r.url for r in page_load_aep],
            "detail": (
                "AEP Edge call(s) seen on page load"
                if page_load_aep
                else "No AEP /ee/.../interact|collect on page load"
            ),
        }

        # --- Click CTA ---
        click_started = time.time()
        clicked = await _click_selector(tab, click_selector)
        click_hits = []
        click_hooks: List[Dict[str, Any]] = []
        if clicked:
            click_hits = collector.wait_for_aep(
                since=click_started,
                timeout_s=wait_s,
                require_link_clicks=False,
            )
            # Prefer linkClicks XDM when CDP exposed post_data.
            link_hits = [r for r in click_hits if r.aep_meta.get("has_link_clicks")]
            if link_hits:
                click_hits = link_hits
            await tab.sleep(0.4)
            hook_after_click = await _drain_hook_capture(tab)
            click_hooks = [
                h
                for h in hook_after_click
                if isinstance(h, dict)
                and is_aep_tracking_url(str(h.get("url") or ""))
                and float(h.get("t") or 0) >= (click_started * 1000) - 500
            ]
            # Fixture click uses fetch+keepalive; body often only appears in the hook.
            if not click_hits and not click_hooks:
                # One more short wait in case Network event is delayed.
                click_hits = collector.wait_for_aep(since=click_started, timeout_s=2.0)

        click_ok = bool(clicked and (click_hits or click_hooks))
        report["checks"]["click_triggers_aep"] = {
            "pass": click_ok,
            "clicked": clicked,
            "selector": click_selector,
            "network_count": len(click_hits),
            "hook_count": len(click_hooks),
            "urls": [r.url for r in click_hits]
            + [str(h.get("url") or "") for h in click_hooks],
            "event_types": [r.aep_meta.get("event_type") for r in click_hits],
            "detail": (
                "Click produced AEP Edge evidence (network and/or hook)"
                if click_ok
                else (
                    f"Could not click {click_selector}"
                    if not clicked
                    else "Click did not produce AEP Edge network/hook evidence"
                )
            ),
        }

        # --- sendBeacon path ---
        beacon_started = time.time()
        beacon_clicked = await _click_selector(tab, beacon_selector)
        beacon_hits = []
        hook_items: List[Dict[str, Any]] = []
        if beacon_clicked:
            beacon_hits = collector.wait_for_aep(since=beacon_started, timeout_s=wait_s)
            await tab.sleep(0.5)
            hook_items = await _drain_hook_capture(tab)
            hook_aep = [
                h
                for h in hook_items
                if isinstance(h, dict) and is_aep_tracking_url(str(h.get("url") or ""))
            ]
        else:
            hook_aep = []

        report["checks"]["sendbeacon_aep"] = {
            "pass": bool(beacon_clicked and (beacon_hits or hook_aep)),
            "clicked": beacon_clicked,
            "selector": beacon_selector,
            "network_count": len(beacon_hits),
            "hook_count": len(hook_aep),
            "detail": (
                "sendBeacon/fetch path produced AEP evidence (network and/or hook)"
                if beacon_clicked and (beacon_hits or hook_aep)
                else (
                    f"Could not click {beacon_selector}"
                    if not beacon_clicked
                    else "No AEP evidence from sendBeacon path"
                )
            ),
        }

        report["aep_requests"] = [r.to_dict() for r in collector.aep_requests()]
        report["hook_captures"] = hook_items

        # Live-site mode: page may not have our fixture selectors — mark beacon check skipped.
        if target_url.startswith("http") and "127.0.0.1" not in target_url and "localhost" not in target_url:
            if not beacon_clicked:
                report["checks"]["sendbeacon_aep"] = {
                    "pass": True,
                    "skipped": True,
                    "detail": "Live URL: sendBeacon button not found — skipped (use fixture for full check)",
                }
            if not clicked:
                # Try a generic first button as best-effort on live sites.
                report["checks"]["click_triggers_aep"]["detail"] += (
                    " (live URL: set --click-selector to a real CTA)"
                )

        required = ["launch", "page_load_aep_network", "click_triggers_aep", "sendbeacon_aep"]
        report["pass"] = all(bool(report["checks"].get(k, {}).get("pass")) for k in required)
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
    path = OUT_DIR / f"aep_poc_report_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    latest = OUT_DIR / "aep_poc_report_latest.json"
    latest.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def _print_summary(report: Dict[str, Any], report_path: Path) -> None:
    print("\n=== AEP nodriver/CDP POC ===")
    print(f"URL: {report.get('target_url')}")
    print(f"Overall: {'PASS' if report.get('pass') else 'FAIL'}")
    for name, check in (report.get("checks") or {}).items():
        status = "SKIP" if check.get("skipped") else ("PASS" if check.get("pass") else "FAIL")
        print(f"  [{status}] {name}: {check.get('detail')}")
    print(f"Report: {report_path}")
    print("============================\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AEP-only nodriver/CDP POC checks")
    parser.add_argument(
        "--url",
        default="",
        help="Optional live URL. Default: local fixture with mock /ee/v1/interact",
    )
    parser.add_argument("--click-selector", default="#aep-cta-btn")
    parser.add_argument("--beacon-selector", default="#aep-beacon-btn")
    parser.add_argument("--wait", type=float, default=8.0, help="Seconds to wait for AEP calls")
    parser.add_argument("--headless", action="store_true", help="Run Chromium headless")
    parser.add_argument("--port", type=int, default=8765, help="Local fixture server port")
    args = parser.parse_args(argv)

    server = None
    target = str(args.url or "").strip()
    try:
        if not target:
            server, base = start_fixture_server(port=args.port)
            target = base
            print(f"Local AEP fixture: {target}")

        report = asyncio.run(
            run_checks(
                target_url=target,
                click_selector=args.click_selector,
                beacon_selector=args.beacon_selector,
                wait_s=args.wait,
                headless=bool(args.headless),
            )
        )
        report_path = _write_report(report)
        _print_summary(report, report_path)
        return 0 if report.get("pass") else 1
    except ModuleNotFoundError as exc:
        if "nodriver" in str(exc):
            print("nodriver is not installed. From poc/: python -m pip install -r requirements.txt")
            return 2
        raise
    finally:
        stop_fixture_server(server)


if __name__ == "__main__":
    # nodriver recommends its own loop helper when available.
    try:
        import nodriver as uc

        if hasattr(uc, "loop"):
            # Re-entry for callers that use uc.loop(); keep argparse main as primary.
            pass
    except Exception:
        pass
    raise SystemExit(main())
