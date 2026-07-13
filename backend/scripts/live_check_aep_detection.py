"""Live verification of AEP interaction detection against the ground-truth call log.

Phase-4 live checks (docs/AEP-Interaction-Detection-Fix-Plan.md): drives the REAL probe
code (the same functions the audit engine calls) on a live reference site in a headed
browser, and compares each produced scenario's verdict to the expectation recorded in
docs/aep-interaction-call-log/. Artifacts go to
logs/aep-interaction-tests/<date>/<category-slug>/<key>/.

Usage (from backend/, venv python):
    python scripts/live_check_aep_detection.py --family auth
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from core.audit.sendbeacon_hook import SENDBEACON_CAPTURE_HOOK_SCRIPT  # noqa: E402

RUN_DATE = datetime.now().strftime("%Y-%m-%d")
OUTPUT_ROOT = BACKEND_DIR.parent / "logs" / "aep-interaction-tests" / RUN_DATE
LUMA = "https://luma.enablementadobe.com/"
BENCH = "https://localhost:8443/interactions.html"

# Hosts our live tooling may LOAD PAGES from. Anything else gets its document request aborted:
# the bench's WhatsApp/social element opens api.whatsapp.com in a real tab on every sweep
# otherwise. Tracking beacons (adobedc.net, demdex.net, ...) are fetch/xhr — never document
# loads — so they pass through untouched.
NAV_ALLOWED_HOSTS = ("localhost", "xerabankaep.xerago.com", "luma.enablementadobe.com")


async def install_external_nav_guard(context) -> None:
    """Abort third-party page navigations and close any popup tab they spawn."""
    from urllib.parse import urlparse

    async def _route(route):
        request = route.request
        try:
            if request.resource_type == "document":
                host = (urlparse(request.url).hostname or "").lower()
                if not any(host == h or host.endswith("." + h) for h in NAV_ALLOWED_HOSTS):
                    print(f"  [nav-guard] blocked external navigation: {request.url[:90]}")
                    await route.abort()
                    return
        except Exception:
            pass
        await route.continue_()

    await context.route("**/*", _route)

    def _on_page(page) -> None:
        async def _close_if_popup() -> None:
            try:
                if await page.opener() is not None:
                    await page.close()
                    print("  [nav-guard] closed popup tab")
            except Exception:
                pass

        asyncio.ensure_future(_close_if_popup())

    context.on("page", _on_page)

# expectation per (family, key): scenario status the live run must produce, given the
# ground truth captured 2026-07-12 (docs/aep-interaction-call-log/).
AUTH_EXPECTATIONS: Dict[str, Dict[str, Any]] = {
    "login": {"status": "PASS", "reason": "Luma login submit fires linkClicks name='SIGN IN'"},
    "signup": {"status": "PASS", "reason": "register-form submit click fires linkClicks (submission suppressed)"},
    # absent on Luma — the probe must simply produce no scenario (no false verdicts)
    "password_toggle": {"absent": True},
    "otp_verification": {"absent": True},
    "forgot_password": {"absent": True},
    "social_login": {"absent": True},
}


def _slug(category: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", category.lower()).strip("-")


def _save(category: str, key: str, payload: Dict[str, Any]) -> Path:
    out_dir = OUTPUT_ROOT / _slug(category) / key
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "live-check.json"
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return path


async def check_auth() -> List[Dict[str, Any]]:
    """Authentication Interactions on Luma: run the real run_auth_probe end-to-end."""
    from playwright.async_api import async_playwright

    from core.interaction.probes.auth_probe import run_auth_probe

    category = "Authentication Interactions"
    results: List[Dict[str, Any]] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        await install_external_nav_guard(context)
        await context.add_init_script(SENDBEACON_CAPTURE_HOOK_SCRIPT)
        page = await context.new_page()
        await page.goto(LUMA, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(4000)
        await page.click("#signInLink", timeout=5000)
        await page.wait_for_timeout(800)

        scenarios = list(
            await run_auth_probe(
                page, prescriptive_mode=True, platform="aep_websdk", session=None
            )
        )
        # the register form only renders after its tab is opened — probe again for signup
        try:
            await page.click("button.auth-tab[data-tab='register']", timeout=3000)
            await page.wait_for_timeout(800)
            scenarios.extend(
                await run_auth_probe(
                    page, prescriptive_mode=True, platform="aep_websdk", session=None
                )
            )
        except Exception:
            pass
        await browser.close()

    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for scenario in scenarios:
        by_key.setdefault(str(scenario.get("interaction_filter_key")), []).append(scenario)

    for key, expectation in AUTH_EXPECTATIONS.items():
        rows = by_key.get(key, [])
        if expectation.get("absent"):
            ok = not rows
            observed = f"{len(rows)} scenario(s)"
        else:
            statuses = [r.get("status") for r in rows]
            ok = expectation["status"] in statuses
            observed = ",".join(str(s) for s in statuses) or "no scenario"
        record = {
            "category": category,
            "key": key,
            "expected": expectation,
            "observed": observed,
            "scenarios": rows,
            "result": "PASS" if ok else "FAIL",
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "site": LUMA,
        }
        path = _save(category, key, record)
        results.append({"key": key, "result": record["result"], "observed": observed,
                        "artifact": str(path)})
    return results


async def check_keepalive() -> List[Dict[str, Any]]:
    """Fix F5: the PRODUCT capture path must recover a navigating click's linkClicks body.

    Uses the real audit context factory (new_audit_browser_context — installs both in-page
    hooks) and the real capture_tracking_during. Ground truth: on xerabank, clicking
    'Navigation Interactions → Menu navigation' (.main-nav a) fires a fetch-keepalive
    /ee collect whose body was invisible pre-F5 (call-log menu_navigation.md)."""
    from playwright.async_api import async_playwright

    from core.browser.audit_browser import new_audit_browser_context
    from core.interaction.probes.beacon_capture import capture_tracking_during
    from util.aep_xdm_utils import parse_aep_post_data, push_is_xdm_interaction

    category = "Navigation Interactions"
    site = "https://xerabankaep.xerago.com/index.html"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await new_audit_browser_context(browser)
        await install_external_nav_guard(context)
        page = await context.new_page()
        await page.goto(site, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(4000)

        async def _click_nav() -> None:
            await page.click(".main-nav a[href='about.html']", timeout=5000)
            await page.wait_for_timeout(1500)

        capture = await capture_tracking_during(page, _click_nav)
        await browser.close()

    recovered = []
    for beacon in capture.beacons:
        for push in parse_aep_post_data(beacon.post_data or ""):
            if push_is_xdm_interaction(push):
                recovered.append({"url": beacon.url[:90], "event": push.get("event")})
    ok = any(r["event"] == "web.webinteraction.linkclicks" for r in recovered)
    record = {
        "category": category,
        "key": "menu_navigation",
        "expected": {"recovered_linkclicks_body": True,
                     "reason": "pre-F5 this beacon had post_data=None (fetch keepalive)"},
        "observed": recovered or "no interaction bodies recovered",
        "beacons_total": len(capture.beacons),
        "interaction_count": capture.interaction_count,
        "result": "PASS" if ok else "FAIL",
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "site": site,
    }
    path = _save(category, "menu_navigation", record)
    return [{"key": "menu_navigation (F5 keepalive recovery)", "result": record["result"],
             "observed": str(recovered)[:120], "artifact": str(path)}]


async def check_image_click() -> List[Dict[str, Any]]:
    """Click Interactions → Image click on xerabank: real run_image_click_probe end-to-end.

    Post-F5 the probe restores the page after each navigating image click and the keepalive
    hook recovers the click body, so the scenario must verdict PASS (ground truth: image-anchor
    clicks fire automatic linkClicks — call-log image_click.md) and the page must end up back
    on the start URL."""
    from playwright.async_api import async_playwright

    from core.browser.audit_browser import new_audit_browser_context
    from core.interaction.probes.image_click_probe import run_image_click_probe

    category = "Click Interactions"
    site = "https://xerabankaep.xerago.com/index.html"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await new_audit_browser_context(browser)
        await install_external_nav_guard(context)
        page = await context.new_page()
        await page.goto(site, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(4000)
        scenarios = await run_image_click_probe(
            page, prescriptive_mode=True, platform="aep_websdk", session=None
        )
        final_url = page.url
        await browser.close()

    statuses = [s.get("status") for s in scenarios]
    ok = bool(scenarios) and "PASS" in statuses and final_url == site
    record = {
        "category": category,
        "key": "image_click",
        "expected": {"status": "PASS", "restored_to": site},
        "observed": {"statuses": statuses, "final_url": final_url},
        "scenarios": scenarios,
        "result": "PASS" if ok else "FAIL",
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "site": site,
    }
    path = _save(category, "image_click", record)
    return [{"key": "image_click", "result": record["result"],
             "observed": f"statuses={statuses} restored={final_url == site}",
             "artifact": str(path)}]


async def check_bench_no_false_pass() -> List[Dict[str, Any]]:
    """Whole-bench run of the REAL probe dispatcher against the tracking-absent bench.

    The bench (https://localhost:8443/interactions.html) has every interaction's element but its
    Launch container has NO rules, and Phase-2 ground truth showed only anchors/form-submits fire
    (alloy automatic click collection). So for every probe-driven key whose element is present but
    untracked, the detection MUST NOT report PASS — a PASS here is a false positive, exactly the
    contamination class F7/F8 target. Keys backed by a real anchor (automatic linkClicks) are
    allowed to PASS and are listed in ANCHOR_BACKED.
    """
    from playwright.async_api import async_playwright

    from core.audit.interaction_scope import InteractionScopeRunner
    from core.browser.audit_browser import new_audit_browser_context
    from core.interaction.probes.runner import run_interaction_probes

    # Ground truth (bench/_summary.json + probe-evidence inspection, 2026-07-12): on the bench these
    # keys' probed elements are real anchors or form submit buttons, which alloy's AUTOMATIC click
    # collection tracks as web.webinteraction.linkClicks even with zero deployed rules. A PASS here
    # is therefore correct, not a false positive — and since F8 attribution landed, each such PASS
    # additionally proves the captured beacon NAMES that same control.
    #   breadcrumb_navigation / pagination: bench uses <a href="#ix-selectnav"> and .page-link anchors
    #   login / signup:                     submit-button clicks ("SIGN IN" / "Create account")
    ANCHOR_BACKED = {"category_selection", "sidebar_navigation", "anchor_link_navigation",
                     "login", "signup", "forgot_password", "card_click", "text_link",
                     "menu_navigation", "breadcrumb_navigation", "pagination",
                     "click_phone", "click_whatsapp", "image_click", "logo_home"}

    category = "All (bench sweep)"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await new_audit_browser_context(browser)
        await install_external_nav_guard(context)
        page = await context.new_page()
        await page.goto(BENCH, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(4000)
        scenarios = await run_interaction_probes(
            page,
            scope_runner=InteractionScopeRunner(None),
            audit_type="aep_websdk",
            discovery_mode="prescriptive",
        )
        await browser.close()

    by_key: Dict[str, List[str]] = {}
    for scenario in scenarios:
        by_key.setdefault(str(scenario.get("interaction_filter_key")), []).append(
            str(scenario.get("status"))
        )

    false_passes = {
        key: statuses
        for key, statuses in by_key.items()
        if key not in ANCHOR_BACKED and "PASS" in statuses
    }
    # Two-sided since the adaptive drain landed: an anchor-backed key that never PASSes is a
    # false NEGATIVE (its automatic linkClicks beacon was lost or misattributed).
    missed_passes = {
        key: by_key.get(key, [])
        for key in sorted(ANCHOR_BACKED)
        if by_key.get(key) and "PASS" not in by_key.get(key, [])
    }
    record = {
        "category": category,
        "site": BENCH,
        "expected": "no PASS for any probe-driven key whose element is untracked on the bench",
        "keys_probed": len(by_key),
        "scenarios_total": len(scenarios),
        "verdicts_by_key": by_key,
        "false_passes": false_passes,
        "missed_passes": missed_passes,
        "anchor_backed_allowed": sorted(ANCHOR_BACKED),
        "result": "PASS" if not false_passes and not missed_passes else "FAIL",
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }
    path = _save(category, "bench-sweep", record)
    return [{"key": f"bench sweep ({len(by_key)} keys, {len(scenarios)} scenarios)",
             "result": record["result"],
             "observed": f"false_passes={list(false_passes) or 'none'} missed_passes={list(missed_passes) or 'none'}",
             "artifact": str(path)}]


async def check_luma_sweep() -> List[Dict[str, Any]]:
    """Whole-probe sweep on Luma — the only reference site with a REAL, non-trivial rule set.

    Luma is instrumented by Adobe's own tutorial property, so keys whose elements exist there are
    provable against genuine site-owned tracking (not just alloy's automatic click collection).
    Every key with a scenario is recorded with its verdict so the progress doc can cite it.
    """
    from playwright.async_api import async_playwright

    from core.audit.interaction_scope import InteractionScopeRunner
    from core.browser.audit_browser import new_audit_browser_context
    from core.interaction.probes.runner import run_interaction_probes

    category = "All (Luma sweep)"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await new_audit_browser_context(browser)
        await install_external_nav_guard(context)
        page = await context.new_page()
        await page.goto(LUMA, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(4000)
        scenarios = await run_interaction_probes(
            page,
            scope_runner=InteractionScopeRunner(None),
            audit_type="aep_websdk",
            discovery_mode="prescriptive",
        )
        await browser.close()

    by_key: Dict[str, List[str]] = {}
    for scenario in scenarios:
        by_key.setdefault(str(scenario.get("interaction_filter_key")), []).append(
            str(scenario.get("status"))
        )
    proven = sorted(k for k, v in by_key.items() if "PASS" in v)
    record = {
        "category": category,
        "site": LUMA,
        "keys_with_scenarios": sorted(by_key),
        "verdicts_by_key": by_key,
        "keys_proven_passing_on_luma": proven,
        "scenarios": scenarios,
        "result": "PASS" if by_key else "FAIL",
        "checked_at": datetime.now().isoformat(timespec="seconds"),
    }
    path = _save(category, "luma-sweep", record)
    return [{"key": f"luma sweep ({len(by_key)} keys with scenarios)", "result": record["result"],
             "observed": f"proven PASS on Luma: {proven}", "artifact": str(path)}]


FAMILIES = {
    "auth": check_auth,
    "keepalive": check_keepalive,
    "image-click": check_image_click,
    "bench": check_bench_no_false_pass,
    "luma": check_luma_sweep,
}


def main() -> None:
    if sys.stdout and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=sorted(FAMILIES), required=True)
    args = parser.parse_args()
    results = asyncio.run(FAMILIES[args.family]())
    failed = [r for r in results if r["result"] != "PASS"]
    for r in results:
        print(f"{r['result']:4s} {r['key']:18s} observed={r['observed']}")
    print(f"\n{len(results) - len(failed)}/{len(results)} live checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
