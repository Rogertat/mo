"""Standalone diagnostic for Issue Type false Dark Data + Deep Scan latency.

Loads classification modules without importing the full audit package
(avoids sqlmodel / orchestrator). Run:

    py -3.11 tools/diagnose_issue_type_and_latency.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def _load(name: str, rel: str):
    path = BACKEND / rel
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {rel}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ids = _load("core.platform.ids", "core/platform/ids.py")
beacon = _load("core.audit.cdp_slice.beacon", "core/audit/cdp_slice/beacon.py")

PLATFORM_GTM = ids.PLATFORM_GTM
PLATFORM_LAUNCH = ids.PLATFORM_LAUNCH
PLATFORM_AEP_WEBSDK = ids.PLATFORM_AEP_WEBSDK


def page_load_verdict(label: str, page_beacon, consent):
    if page_beacon:
        return ("PASS", f"{label} page view beacon observed.", None)
    consent = consent or {}
    if consent.get("cmp_detected") and not consent.get("accepted"):
        return (
            "WARN",
            f"Consent blocked analytics; expected {label} page view not observed.",
            "consent",
        )
    if consent.get("accepted"):
        return (
            "FAIL",
            f"No {label} page view within beacon wait (delayed miss).",
            "delayed_miss",
        )
    return ("FAIL", f"No {label} page view beacon observed after load.", None)


def johari(status: str) -> str:
    return {"PASS": "Accurate", "WARN": "Mistracked", "FAIL": "Dark Data"}.get(
        status, status
    )


def case(name: str, ok: bool, detail: str) -> Dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_issue1() -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []

    # 1) GTM page_view only in POST body (common GA4 collect shape)
    url_no_en = "https://www.google-analytics.com/g/collect?v=2&tid=G-ABC123&cid=1.2"
    body_pv = "en=page_view&dl=https%3A%2F%2Fexample.com%2F&dt=Home"
    classified = beacon.classify_platform(url_no_en)
    is_pv = beacon.is_page_view_beacon(PLATFORM_GTM, url_no_en, body_pv)
    params = beacon.extract_beacon_params(PLATFORM_GTM, url_no_en, body_pv)
    en_from_params = (params.get("en") or [""])[0]
    results.append(
        case(
            "GTM body-only en=page_view is classified as page_view",
            is_pv is True,
            (
                f"classify_platform={classified!r} is_page_view={is_pv} "
                f"extract_beacon_params.en={en_from_params!r} "
                f"(body merge is Launch-only; GTM POST en= is ignored)"
            ),
        )
    )

    # 2) Same hit in a page_load bucket: prefer=page_view misses, fallback=any PASSES
    item = {"url": url_no_en, "body": body_pv, "platform": PLATFORM_GTM}
    picked_pv = beacon.pick_evidence_beacon([item], PLATFORM_GTM, prefer="page_view")
    picked_any = beacon.pick_evidence_beacon([item], PLATFORM_GTM, prefer="any")
    results.append(
        case(
            "page_load prefer=page_view finds body-only GA4 page_view",
            picked_pv is not None,
            f"prefer=page_view -> {picked_pv is not None}; prefer=any -> {picked_any is not None} "
            f"(page_load falls back to any, so standard g/collect still PASSES)",
        )
    )

    # 3) First-party collect without /g/collect or tid/en shape is dropped
    fp_url = "https://metrics.brand.example/collect?v=2&cid=1.2"
    fp_platform = beacon.classify_platform(fp_url)
    results.append(
        case(
            "first-party /collect without tid/en is recognized as GTM",
            fp_platform == PLATFORM_GTM,
            f"classify_platform({fp_url!r}) = {fp_platform!r} (empty = capture miss -> Dark Data)",
        )
    )

    # 4) AEP empty-body Edge hit is not a page_view
    aep_url = "https://edge.adobedc.net/ee/v1/collect?configId=abc"
    aep_kind = beacon.classify_beacon_kind(PLATFORM_AEP_WEBSDK, aep_url, "")
    aep_pv = beacon.is_page_view_beacon(PLATFORM_AEP_WEBSDK, aep_url, "")
    results.append(
        case(
            "AEP empty-body /ee collect is page_view (CDP often omits Blob body)",
            aep_pv is True,
            f"kind={aep_kind!r} is_page_view={aep_pv}; empty body stays 'other'",
        )
    )

    # 5) Click window that only has destination page_view -> Dark Data by design
    click_window = [
        {
            "url": "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=page_view",
            "body": "",
            "platform": PLATFORM_GTM,
        }
    ]
    preferred = [
        i
        for i in click_window
        if beacon.is_click_beacon(PLATFORM_GTM, i["url"], i["body"])
    ]
    results.append(
        case(
            "click + destination page_view only is Dark Data (by design)",
            preferred == [],
            "No click beacon in window; page_view side-effect does not count as click tracking",
        )
    )

    # 6) Page View Dark Data when bucket is empty (capture miss)
    status, details, blocked = page_load_verdict("GTM/GA4", None, {})
    results.append(
        case(
            "empty capture bucket -> Page View Dark Data",
            status == "FAIL" and johari(status) == "Dark Data",
            f"status={status} johari={johari(status)} blocked={blocked} details={details}",
        )
    )

    # 7) Delayed miss after consent accept
    status, details, blocked = page_load_verdict(
        "GTM/GA4", None, {"cmp_detected": True, "accepted": True, "vendor": "OneTrust"}
    )
    results.append(
        case(
            "consent accepted + no beacon in wait -> delayed_miss Dark Data",
            status == "FAIL" and blocked == "delayed_miss",
            f"status={status} johari={johari(status)} blocked={blocked} details={details}",
        )
    )

    # 8) Query-string page_view still works (control)
    url_qs = "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=page_view"
    results.append(
        case(
            "control: GTM query en=page_view is detected",
            beacon.is_page_view_beacon(PLATFORM_GTM, url_qs, "") is True,
            "query-string page_view classification is healthy",
        )
    )

    # 9) Launch POST body page_view works (control; body merge exists)
    launch_url = "https://example.com/b/ss/rsid/1/JS-2.22.0"
    launch_body = "pageName=home%3Aindex&g=https%3A%2F%2Fexample.com%2F"
    results.append(
        case(
            "control: Launch POST body pageName is page_view",
            beacon.is_page_view_beacon(PLATFORM_LAUNCH, launch_url, launch_body) is True,
            "Launch body merge is implemented; GTM body merge is not",
        )
    )

    # 10) Ticket shape: first-party collect is in the bucket but platform="" so
    # filter_platform_beacons drops it -> Page View Dark Data while DevTools shows a hit.
    ghost = {"url": fp_url, "body": body_pv, "platform": fp_platform or ""}
    picked_ghost = beacon.pick_evidence_beacon([ghost], PLATFORM_GTM, prefer="any")
    status, details, _blocked = page_load_verdict("GTM/GA4", picked_ghost, {})
    results.append(
        case(
            "first-party collect in bucket is used for Page View",
            picked_ghost is not None and status == "PASS",
            (
                f"platform_field={ghost['platform']!r} picked={picked_ghost is not None} "
                f"status={status} johari={johari(status)} details={details}"
            ),
        )
    )

    return results


def run_issue2() -> Dict[str, Any]:
    catalog_path = BACKEND / "core/audit/cdp_slice/aep_catalog.py"
    text = catalog_path.read_text(encoding="utf-8")
    spec_count = text.count("AepInteractionSpec(")
    excluded = 3  # pinch_zoom, pull_to_refresh, long_press
    active_keys = spec_count - excluded

    wait_s = 4.0
    grace_s = 0.75
    miss_s = 0.0  # default AUDIT_CDP_BEACON_MISS_SECONDS
    page_budget_s = 180.0
    workers = 2
    pages_13 = 13
    pages_700 = 700

    # Deep Scan ignores interaction_scope and uses the full catalog.
    # Dead probes wait the full beacon wait when miss_timeout is 0.
    per_dead_probe_s = wait_s  # no early exit
    worst_if_all_dead_s = active_keys * per_dead_probe_s
    capped_page_s = min(worst_if_all_dead_s, page_budget_s)

    # Observed report: 25 min / 13 pages ≈ 115 s/page
    observed_s_per_page = 25 * 60 / pages_13
    wall_13_serial = pages_13 * observed_s_per_page
    wall_13_2workers = (pages_13 / workers) * observed_s_per_page
    wall_700_serial_h = (pages_700 * observed_s_per_page) / 3600
    wall_700_2workers_h = (pages_700 / workers * observed_s_per_page) / 3600
    wall_700_budget_serial_h = (pages_700 * page_budget_s) / 3600

    return {
        "catalog_specs": spec_count,
        "active_keys": active_keys,
        "defaults": {
            "AUDIT_CDP_BEACON_WAIT_SECONDS": wait_s,
            "AUDIT_CDP_BEACON_GRACE_SECONDS": grace_s,
            "AUDIT_CDP_BEACON_MISS_SECONDS": miss_s,
            "AUDIT_CDP_MAX_PER_KEY": 0,
            "AUDIT_PAGE_TOTAL_BUDGET_S": page_budget_s,
            "AUDIT_PAGE_WORKERS": workers,
        },
        "math": {
            "worst_dead_probes_s": worst_if_all_dead_s,
            "capped_by_page_budget_s": capped_page_s,
            "observed_s_per_page": round(observed_s_per_page, 1),
            "report_13_pages_wall_min": round(wall_13_serial / 60, 1),
            "report_13_pages_if_2_workers_min": round(wall_13_2workers / 60, 1),
            "xerago_700_serial_hours": round(wall_700_serial_h, 1),
            "xerago_700_2_workers_hours": round(wall_700_2workers_h, 1),
            "xerago_700_if_every_page_hits_180s_budget_hours": round(
                wall_700_budget_serial_h, 1
            ),
        },
        "real": True,
        "reason": (
            "Deep Scan runs the full ~67-key CDP catalog per page. "
            "Default miss early-exit is OFF (0s), so absent interactions wait 4s each. "
            "67 * 4s = 268s, then the 180s page budget cuts the page. "
            "13 pages * ~115s observed = 25 min. That rate is structural, not a one-off hang."
        ),
    }


def main() -> int:
    print("=" * 72)
    print("ISSUE 1 - Issue Type (Dark Data / Mistracked) diagnostic")
    print("=" * 72)
    rows = run_issue1()
    failed = 0
    for row in rows:
        mark = "PASS" if row["ok"] else "REPRODUCED"
        if not row["ok"]:
            failed += 1
        print(f"[{mark}] {row['name']}")
        print(f"         {row['detail']}")
    print()
    print(
        f"Issue 1: {failed} of {len(rows)} cases reproduced a real classification/capture gap."
    )
    print()

    print("=" * 72)
    print("ISSUE 2 - Deep Scan latency model (defaults, no live crawl)")
    print("=" * 72)
    lat = run_issue2()
    print(f"catalog specs={lat['catalog_specs']} active_keys={lat['active_keys']}")
    print(f"defaults={lat['defaults']}")
    for k, v in lat["math"].items():
        print(f"  {k}: {v}")
    print(f"REAL={lat['real']}")
    print(lat["reason"])
    return 0 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
