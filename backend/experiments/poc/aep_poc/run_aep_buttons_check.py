"""Scan a live URL: discover clickable controls, click each, report AEP pass/fail.

Usage:
  cd backend/poc
  python -m aep_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html
  python -m aep_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html --max 20 --headless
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
from aep_poc.network_collector import AepNetworkCollector

OUT_DIR = ROOT / "out"
STAMP_ATTR = "data-aep-poc-btn"

# Mirrors audit image/button discovery loosely — buttons, links-as-buttons, role=button cards.
DISCOVER_BUTTONS_JS = f"""
(() => {{
  const ATTR = {json.dumps(STAMP_ATTR)};
  document.querySelectorAll('[' + ATTR + ']').forEach((el) => el.removeAttribute(ATTR));

  // Reveal scroll-animated nodes (opacity:0 until .visible) so they are discoverable.
  document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {{
    el.classList.add('visible');
  }});

  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
  const sel = [
    'button:not([disabled])',
    'input[type="button"]:not([disabled])',
    'input[type="submit"]:not([disabled])',
    'a[role="button"]',
    '[role="button"]',
    'a.btn',
    'a.button',
    'a.btn-primary',
    '.btn:not(div):not(section)',
    '.team-card',
    '[data-leader-id]',
  ].join(',');

  const nodes = Array.from(document.querySelectorAll(sel));
  const seen = new Set();
  const out = [];

  const isVisible = (el) => {{
    try {{
      const st = window.getComputedStyle(el);
      if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
      const r = el.getBoundingClientRect();
      // Allow opacity:0 (animate-on-scroll) as long as the box has size.
      return r.width > 2 && r.height > 2;
    }} catch (e) {{
      return false;
    }}
  }};

  for (const el of nodes) {{
    if (!isVisible(el)) continue;
    // Prefer the outer interactive control when nested (e.g. img inside role=button).
    const interactiveParent = el.closest('[role="button"], button, a, .team-card, [data-leader-id]');
    const target = interactiveParent || el;
    if (seen.has(target)) continue;
    seen.add(target);

    const idx = out.length + 1;
    target.setAttribute(ATTR, String(idx));
    const text = clean(
      target.getAttribute('aria-label')
      || target.innerText
      || target.textContent
      || target.getAttribute('value')
      || target.getAttribute('title')
      || target.tagName
    ).slice(0, 120);
    const tag = (target.tagName || '').toLowerCase();
    const role = clean(target.getAttribute('role') || '');
    const href = clean(target.getAttribute('href') || target.href || '');
    out.push({{
      index: idx,
      tag,
      role,
      text: text || ('control-' + idx),
      href,
      selector: '[' + ATTR + '=\"' + idx + '\"]',
    }});
  }}
  return JSON.stringify(out);
}})()
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}h {mins}m {secs}s"
    if mins:
        return f"{mins}m {secs}s"
    return f"{secs}s"


def _safe_print(msg: str) -> None:
    """Avoid UnicodeEncodeError on Windows cp1252 consoles."""
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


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


async def _discover_buttons(tab: Any) -> List[Dict[str, Any]]:
    # Ensure long pages reveal below-fold content before discovery.
    try:
        await tab.evaluate(
            """
            (() => {
              document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {
                el.classList.add('visible');
              });
              window.scrollTo(0, Math.min(800, document.body.scrollHeight || 800));
              return true;
            })()
            """
        )
        await tab.sleep(0.6)
        await tab.evaluate("window.scrollTo(0, 0); true;")
        await tab.sleep(0.3)
    except Exception:
        pass

    raw = await tab.evaluate(DISCOVER_BUTTONS_JS)
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict) and "index" in raw:
        return [raw]
    if isinstance(raw, str):
        text = raw.strip()
        # Some nodriver builds wrap JS string results in quotes already decoded;
        # others return the JSON string as-is.
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
            if isinstance(data, dict):
                return [data]
        except json.JSONDecodeError:
            # Try stripping wrapping quotes once.
            if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
                try:
                    data = json.loads(text[1:-1])
                    if isinstance(data, list):
                        return [x for x in data if isinstance(x, dict)]
                except Exception:
                    return []
            return []
    return []


async def _click_selector(tab: Any, selector: str) -> bool:
    try:
        el = await tab.select(selector, timeout=4)
        if el is None:
            return False
        await el.click()
        return True
    except Exception:
        try:
            result = await tab.evaluate(
                f"""
                (() => {{
                  const el = document.querySelector({json.dumps(selector)});
                  if (!el) return false;
                  el.scrollIntoView({{block: 'center', inline: 'nearest'}});
                  el.click();
                  return true;
                }})()
                """
            )
            return bool(result)
        except Exception:
            return False


async def _restore_page(tab: Any, url: str) -> None:
    try:
        # Always try to dismiss overlays before deciding whether to reload.
        try:
            await tab.evaluate(
                """
                (() => {
                  const closers = document.querySelectorAll(
                    '[aria-label*="close" i], [data-dismiss], .close, .modal .btn-close, button.close'
                  );
                  closers.forEach((el) => { try { el.click(); } catch (e) {} });
                  document.querySelectorAll('[aria-modal="true"], .modal.show, .overlay.open, .leader-modal, #leaderModal')
                    .forEach((el) => {
                      try {
                        el.classList.remove('show', 'open');
                        el.style.display = 'none';
                        el.setAttribute('aria-hidden', 'true');
                      } catch (e) {}
                    });
                  document.body.classList.remove('modal-open');
                  document.querySelectorAll('.modal-backdrop').forEach((el) => el.remove());
                  return true;
                })()
                """
            )
            await tab.sleep(0.25)
        except Exception:
            pass

        current = ""
        try:
            current = str(getattr(tab, "url", "") or "")
        except Exception:
            current = ""
        same_page = current.split("#")[0].rstrip("/") == url.split("#")[0].rstrip("/")
        if not same_page:
            await tab.get(url)
            await tab.sleep(1.0)
            await _install_hooks(tab)
        # Re-stamp buttons after click / overlay dismiss / reload.
        await _discover_buttons(tab)
    except Exception:
        try:
            await tab.get(url)
            await tab.sleep(1.0)
            await _install_hooks(tab)
            await _discover_buttons(tab)
        except Exception:
            pass


async def _probe_button(
    tab: Any,
    collector: AepNetworkCollector,
    button: Dict[str, Any],
    *,
    page_url: str,
    wait_s: float,
) -> Dict[str, Any]:
    selector = str(button.get("selector") or "")
    label = str(button.get("text") or selector)
    row: Dict[str, Any] = {
        "index": button.get("index"),
        "label": label,
        "tag": button.get("tag"),
        "role": button.get("role"),
        "href": button.get("href"),
        "selector": selector,
        "clicked": False,
        "pass": False,
        "network_count": 0,
        "hook_count": 0,
        "urls": [],
        "event_types": [],
        "detail": "",
    }

    click_started = time.time()
    clicked = await _click_selector(tab, selector)
    row["clicked"] = clicked
    if not clicked:
        row["detail"] = "Could not click control"
        await _restore_page(tab, page_url)
        return row

    hits = collector.wait_for_aep(since=click_started, timeout_s=wait_s)
    link_hits = [r for r in hits if r.aep_meta.get("has_link_clicks")]
    if link_hits:
        hits = link_hits
    await tab.sleep(0.35)
    hooks = await _drain_hook_capture(tab)
    hook_hits = [
        h
        for h in hooks
        if isinstance(h, dict)
        and is_aep_tracking_url(str(h.get("url") or ""))
        and float(h.get("t") or 0) >= (click_started * 1000) - 500
    ]
    if not hits and not hook_hits:
        hits = collector.wait_for_aep(since=click_started, timeout_s=1.5)

    urls = [r.url for r in hits] + [str(h.get("url") or "") for h in hook_hits]
    event_types = [str(r.aep_meta.get("event_type") or "") for r in hits]
    ok = bool(hits or hook_hits)
    row.update(
        {
            "pass": ok,
            "network_count": len(hits),
            "hook_count": len(hook_hits),
            "urls": urls,
            "event_types": [e for e in event_types if e],
            "detail": (
                "AEP Edge call observed after click"
                if ok
                else "No AEP Edge call after click"
            ),
        }
    )
    await _restore_page(tab, page_url)
    return row


async def run_buttons_scan(
    *,
    target_url: str,
    wait_s: float,
    headless: bool,
    max_buttons: int,
) -> Dict[str, Any]:
    import nodriver as uc

    collector = AepNetworkCollector()
    started_mono = time.perf_counter()
    report: Dict[str, Any] = {
        "started_at": _now_iso(),
        "target_url": target_url,
        "engine": "nodriver+cdp",
        "summary": {},
        "buttons": [],
        "pass": False,
        "duration_seconds": 0.0,
        "duration": "0s",
    }

    browser = None
    try:
        browser = await uc.start(headless=headless)
        tab = await browser.get("about:blank")
        await _enable_network(tab, collector)
        await _install_hooks(tab)

        await tab.get(target_url)
        await tab.sleep(3.0)
        await _install_hooks(tab)

        discovered = await _discover_buttons(tab)
        if not discovered:
            # Retry once after extra settle (slow SPAs / consent banners).
            await tab.sleep(2.0)
            discovered = await _discover_buttons(tab)
        if max_buttons > 0:
            discovered = discovered[:max_buttons]

        report["summary"]["discovered"] = len(discovered)
        _safe_print(f"Discovered {len(discovered)} clickable control(s) on {target_url}")

        results: List[Dict[str, Any]] = []
        for button in discovered:
            label = str(button.get("text") or button.get("selector") or "?")
            _safe_print(f"  probing [{button.get('index')}] {label[:80]} ...")
            collector.clear()
            # Clear in-page hook buffer so previous clicks don't pollute.
            try:
                await tab.evaluate("window.__aepSendBeaconCapture = []; true;")
            except Exception:
                pass
            row = await _probe_button(
                tab,
                collector,
                button,
                page_url=target_url,
                wait_s=wait_s,
            )
            results.append(row)
            status = "PASS" if row.get("pass") else "FAIL"
            _safe_print(f"    -> {status}: {row.get('detail')}")

        passed = [r for r in results if r.get("pass")]
        failed = [r for r in results if not r.get("pass")]
        elapsed = time.perf_counter() - started_mono
        report["buttons"] = results
        report["summary"] = {
            "discovered": len(discovered),
            "probed": len(results),
            "passed": len(passed),
            "failed": len(failed),
            "passed_labels": [r.get("label") for r in passed],
            "failed_labels": [r.get("label") for r in failed],
            "duration_seconds": round(elapsed, 3),
            "duration": _format_duration(elapsed),
        }
        report["pass"] = len(results) > 0 and len(failed) == 0
        report["finished_at"] = _now_iso()
        report["duration_seconds"] = round(elapsed, 3)
        report["duration"] = _format_duration(elapsed)
        return report
    finally:
        # Ensure duration is set even if the scan aborts early.
        if "finished_at" not in report:
            elapsed = time.perf_counter() - started_mono
            report["finished_at"] = _now_iso()
            report["duration_seconds"] = round(elapsed, 3)
            report["duration"] = _format_duration(elapsed)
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
    path = OUT_DIR / f"aep_buttons_poc_report_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    latest = OUT_DIR / "aep_buttons_poc_report_latest.json"
    latest.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def _print_summary(report: Dict[str, Any], report_path: Path) -> None:
    summary = report.get("summary") or {}
    _safe_print("\n=== AEP BUTTON SCAN POC ===")
    _safe_print(f"URL: {report.get('target_url')}")
    _safe_print(
        f"Probed: {summary.get('probed', 0)} | "
        f"Passed: {summary.get('passed', 0)} | "
        f"Failed: {summary.get('failed', 0)}"
    )
    duration = report.get("duration") or summary.get("duration") or "n/a"
    duration_s = report.get("duration_seconds")
    if duration_s is None:
        duration_s = summary.get("duration_seconds")
    if duration_s is not None:
        _safe_print(f"Duration: {duration} ({duration_s}s)")
    else:
        _safe_print(f"Duration: {duration}")
    _safe_print("\nPassed buttons:")
    for label in summary.get("passed_labels") or []:
        _safe_print(f"  [PASS] {label}")
    _safe_print("\nFailed buttons:")
    for label in summary.get("failed_labels") or []:
        _safe_print(f"  [FAIL] {label}")
    if not (summary.get("passed_labels") or summary.get("failed_labels")):
        _safe_print("  (none discovered)")
    _safe_print(f"\nReport: {report_path}")
    _safe_print("===========================\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Discover page buttons and report which fire AEP Edge calls"
    )
    parser.add_argument("--url", required=True, help="Page URL to scan")
    parser.add_argument("--wait", type=float, default=6.0, help="Seconds to wait for AEP after each click")
    parser.add_argument("--max", type=int, default=40, help="Max controls to probe (0 = all)")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args(argv)

    target = str(args.url or "").strip()
    if not target.startswith("http"):
        print("--url must be an http(s) page URL")
        return 2

    try:
        report = asyncio.run(
            run_buttons_scan(
                target_url=target,
                wait_s=args.wait,
                headless=bool(args.headless),
                max_buttons=max(0, int(args.max)),
            )
        )
        report_path = _write_report(report)
        _print_summary(report, report_path)
        # Exit 0 if at least one button passed (useful for live dark-data pages).
        # Use --strict via failed count if needed later.
        return 0 if int((report.get("summary") or {}).get("passed") or 0) > 0 else 1
    except ModuleNotFoundError as exc:
        if "nodriver" in str(exc):
            print(
                "nodriver is not installed. From backend/poc/: "
                "python -m pip install -r requirements.txt"
            )
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
