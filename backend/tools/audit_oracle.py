"""Interaction-detection oracle: compare the project's probes vs payload-level GROUND TRUTH.

Drives a real Chromium (Playwright) against one or more live URLs and, for each, decides whether the
audit's interaction probes (`run_interaction_probes` + internal-search + hover-subtype) agree with the
*real* tracking the site emits. Use it to verify interaction detection or catch a regression.

    python backend/tools/audit_oracle.py <URL> [<URL> ...]

For each URL it prints a human summary plus a machine-readable JSON blob between
<ORACLE_JSON> ... </ORACLE_JSON> markers, and flags mismatches:
  * false_positive  — a probe says PASS, but ground truth shows the interaction is NOT tracked
  * false_negative  — a probe says FAIL, but ground truth shows it IS tracked

GROUND TRUTH is measured independently of the code under test: load the page, BLOCK navigation
(preventDefault on clicks) so an interaction's beacon can't be lost to a page unload, perform each
interaction, and classify every analytics beacon by reading its payload — AEP XDM eventType, Adobe
Analytics `pe=` param, GA4 `en=` event — counting only a real, non-page-view, non-housekeeping event.

Requires: the project venv (Playwright + Chromium installed) and `backend/` importable (handled below).
Read-only: it never writes to the target site or to Adobe; it only navigates and clicks.

See docs/Interaction-Detection-Accuracy.md for the bugs this harness found and the fixes it verified.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from collections import Counter
from urllib.parse import urlparse, parse_qs

# Make `backend/` importable regardless of where this is run from (this file lives in backend/tools/).
_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36")

# Non-interaction events per stack — kept in step with services/interaction_probes/beacon_capture.py
# so the oracle's ground truth reflects "what a human would call a real interaction" (and still flags
# the code if it ever regresses to counting these).
# Mirror of services/interaction_probes/beacon_capture.py. Page views are matched on a
# separator-stripped form so the plural ``pageViews`` (Adobe's canonical spelling) and ``page-view`` /
# ``page_view`` variants are all excluded — not just the literal lowercase singular.
AEP_NON_INTERACTION = {
    "web.webpagedetails.pageview",
    "web.webpagedetails.pageviews",
    "decisioning.propositiondisplay",
    "decisioning.propositionfetch",
}
_AEP_PAGE_VIEW_NORM = {"webwebpagedetailspageview", "webwebpagedetailspageviews", "pageview", "pageviews"}
GA4_NON_INTERACTION = {"page_view", "user_engagement", "session_start", "first_visit"}


def _aep_is_interaction_type(t):
    if t in AEP_NON_INTERACTION:
        return False
    return re.sub(r"[^a-z0-9]", "", t) not in _AEP_PAGE_VIEW_NORM


# --------------------- independent beacon classifier (the oracle) --------------------- #
def classify_beacon(url: str, post_data: str):
    """Return (stack, kind): stack in {aep,adobe_analytics,ga4,gtm,other}; kind in
    {pageview, interaction, unknown}. Reads query AND POST body (batched events live in the body)."""
    u = url.lower()
    try:
        parsed = urlparse(url)
        path = parsed.path or ""
        qs = parse_qs(parsed.query or "")
    except Exception:
        parsed, path, qs = None, "", {}
    body = post_data or ""

    # AEP Edge (/ee interact)
    if "/ee" in path or "/interact" in path or "adobedc" in u or "demdex" in u:
        types = []
        try:
            for e in (json.loads(body) or {}).get("events", []) or []:
                t = str((e.get("xdm") or {}).get("eventType") or "").strip().lower()
                if t:
                    types.append(t)
        except Exception:
            pass
        if not types:
            return ("aep", "unknown")
        return ("aep", "interaction" if any(_aep_is_interaction_type(t) for t in types) else "pageview")

    # Adobe Analytics AppMeasurement (/b/ss/)
    if "/b/ss/" in u:
        if "pe" in qs or "pev2" in qs or re.search(r"(?:^|[&\r\n])pe(?:v2)?=", body):
            return ("adobe_analytics", "interaction")
        return ("adobe_analytics", "pageview")

    # GA4 / GA collect
    host = (parsed.hostname if parsed else "") or ""
    host = host.lower()
    if host.endswith("google-analytics.com") or "/g/collect" in path or "/collect" in path:
        names = [e.lower() for e in qs.get("en", [])]
        names += [m.lower() for m in re.findall(r"(?:^|[?&\r\n])en=([^&\r\n]+)", body)]
        t = str((qs.get("t") or [""])[0]).lower()
        if names:
            return ("ga4", "interaction" if any(n not in GA4_NON_INTERACTION for n in names) else "pageview")
        if t:
            return ("ga4", "pageview" if t == "pageview" else "interaction")
        return ("ga4", "unknown")

    if "googletagmanager.com/gtm" in u:
        return ("gtm", "unknown")
    return ("other", "unknown")


class Recorder:
    def __init__(self):
        self.events = []  # (stack, kind, url)

    def on_request(self, req):
        url = req.url
        u = url.lower()
        if not any(m in u for m in ("/b/ss/", "/ee", "/interact", "adobedc", "demdex",
                                    "google-analytics.com", "/g/collect", "googletagmanager.com")):
            return
        pd = ""
        try:
            if req.method and req.method.upper() == "POST":
                pd = req.post_data or ""
        except Exception:
            pd = ""
        stack, kind = classify_beacon(url, pd)
        if stack in ("aep", "adobe_analytics", "ga4"):
            self.events.append((stack, kind, url[:120]))


async def settle(page, ms):
    try:
        await page.wait_for_timeout(ms)
    except Exception:
        pass


async def ground_truth(context, url):
    rec = Recorder()
    page = await context.new_page()
    page.on("request", rec.on_request)
    gt = {"reachable": False, "final_url": "", "stack": {}, "interactions": {}}
    try:
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        gt["reachable"] = bool(resp and resp.status < 400)
        gt["final_url"] = page.url
    except Exception as e:
        gt["error"] = f"{type(e).__name__}: {e}"
        await page.close()
        return gt, rec
    await settle(page, 4000)

    def fired_since(n):
        evs = rec.events[n:]
        inter = [e for e in evs if e[1] == "interaction"]
        pv = [e for e in evs if e[1] == "pageview"]
        return {"interaction_events": len(inter), "pageview_events": len(pv),
                "tracked": len(inter) > 0, "sample": [f"{e[0]}:{e[1]}" for e in evs[:4]]}

    gt["interactions"]["page_load"] = fired_since(0)

    # Block navigation so a click's beacon can't be lost to a page unload.
    try:
        await page.evaluate(
            "() => { window.__c=0; document.addEventListener('click',"
            " e => { window.__c++; e.preventDefault(); }, true); }"
        )
    except Exception:
        pass

    n = len(rec.events)
    try:
        await page.evaluate(
            "async()=>{for(const f of [0.25,0.5,0.75,1]){window.scrollTo(0,document.body.scrollHeight*f);"
            "await new Promise(r=>setTimeout(r,400));}}"
        )
    except Exception:
        pass
    await settle(page, 1500)
    gt["interactions"]["scroll"] = fired_since(n)

    n = len(rec.events)
    try:
        for el in (await page.query_selector_all("a, button, [role='button']"))[:8]:
            try:
                await el.hover(timeout=1200)
                await settle(page, 200)
            except Exception:
                continue
    except Exception:
        pass
    await settle(page, 1200)
    gt["interactions"]["hover"] = fired_since(n)

    n = len(rec.events)
    try:
        inp = page.locator("input:visible, textarea:visible").first
        if await inp.count():
            await inp.focus(timeout=3000)
            await inp.type("test", delay=40)
            await inp.blur()
    except Exception:
        pass
    await settle(page, 1500)
    gt["interactions"]["form"] = fired_since(n)

    n = len(rec.events)
    try:
        sb = page.locator("input[type='search'], input[name*='q' i], input[placeholder*='search' i]").first
        if await sb.count():
            await sb.fill("test", timeout=3000)
            await sb.press("Enter")
    except Exception:
        pass
    await settle(page, 2500)
    gt["interactions"]["search"] = fired_since(n)

    n = len(rec.events)
    clicked = 0
    try:
        for el in (await page.query_selector_all("a"))[:18]:
            try:
                await el.click(timeout=1500, no_wait_after=True, force=True)
                clicked += 1
                await settle(page, 250)
            except Exception:
                continue
    except Exception:
        pass
    await settle(page, 1500)
    res = fired_since(n)
    res["clicked"] = clicked
    gt["interactions"]["link_click"] = res

    n = len(rec.events)
    try:
        for el in (await page.query_selector_all("button, [role='button'], input[type='submit']"))[:10]:
            try:
                await el.click(timeout=1500, no_wait_after=True, force=True)
                await settle(page, 250)
            except Exception:
                continue
    except Exception:
        pass
    await settle(page, 1500)
    gt["interactions"]["button_click"] = fired_since(n)

    stacks = Counter(e[0] for e in rec.events)
    gt["stack"] = {"aep": stacks.get("aep", 0) > 0,
                   "adobe_analytics": stacks.get("adobe_analytics", 0) > 0,
                   "ga4": stacks.get("ga4", 0) > 0}
    gt["beacon_totals"] = dict(Counter(f"{s}:{k}" for s, k, _ in rec.events))
    await page.close()
    return gt, rec


async def project_probes(context, url):
    from services.interaction_probes.runner import run_interaction_probes
    from services.interaction_probes.internal_search_probe import run_internal_search_probe
    from services.interaction_probes.hover_subtype_probes import run_hover_subtype_probes
    out = []
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await settle(page, 3500)
    except Exception as e:
        await page.close()
        return [{"scenario_id": "NAV", "status": "ERROR", "details": f"{type(e).__name__}: {e}"}]
    for fn, kw in ((run_interaction_probes, dict(audit_type="aep_websdk", include_hover=True)),
                   (run_internal_search_probe, dict(audit_type="aep_websdk")),
                   (run_hover_subtype_probes, {})):
        try:
            rows = await fn(page, **kw)
            for r in rows or []:
                out.append({"scenario_id": r.get("scenario_id", "?"), "status": r.get("status", "?"),
                            "details": r.get("details", "")})
        except Exception as e:
            out.append({"scenario_id": fn.__name__, "status": "ERROR", "details": f"{type(e).__name__}: {e}"})
    await page.close()
    return out


CLICK_FAMILY = {"image_click_tracking", "click_to_phone_tracking", "click_to_whatsapp_tracking",
                "dropdown_menu_tracking", "location_interaction_tracking", "click_to_top_tracking"}
HOVER_FAMILY = {"aep_hover_tracking", "hover_interaction_tracking", "gtm_hover_tracking",
                "hover_tooltip_tracking", "hover_dropdown_tracking", "hover_animation_tracking",
                "hover_zoom_tracking"}


def find_mismatches(gt, probes):
    """Flag probe verdicts that disagree with ground truth. NOTE: ground truth here is per-FAMILY
    (any link/button click vs any hover vs search), not per-element, so a click-family false_negative
    can be a coarseness artifact rather than a real bug — see docs/Interaction-Detection-Accuracy.md."""
    inter = gt.get("interactions", {})
    click_tracked = inter.get("link_click", {}).get("tracked") or inter.get("button_click", {}).get("tracked")
    hover_tracked = inter.get("hover", {}).get("tracked")
    search_tracked = inter.get("search", {}).get("tracked")
    out = []
    for p in probes:
        sid, st = p["scenario_id"], p["status"]
        if st not in ("PASS", "FAIL"):
            continue
        gtv = (click_tracked if sid in CLICK_FAMILY else
               hover_tracked if sid in HOVER_FAMILY else
               search_tracked if sid == "internal_search_tracking" else None)
        if gtv is None:
            continue
        if st == "PASS" and gtv is False:
            out.append({"scenario_id": sid, "kind": "false_positive",
                        "project": "PASS", "ground_truth": "not_tracked"})
        elif st == "FAIL" and gtv is True:
            out.append({"scenario_id": sid, "kind": "false_negative",
                        "project": "FAIL", "ground_truth": "tracked"})
    return out


async def run_one(url):
    from playwright.async_api import async_playwright
    result = {"url": url}
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--disable-http2", "--no-sandbox",
                                                         "--ignore-certificate-errors"])
        ctx = await b.new_context(user_agent=UA, viewport={"width": 1366, "height": 900},
                                  ignore_https_errors=True)
        try:
            gt, _ = await asyncio.wait_for(ground_truth(ctx, url), timeout=150)
        except Exception as e:
            gt = {"reachable": False, "error": f"ground_truth: {type(e).__name__}: {e}"}
        result["ground_truth"] = gt
        if gt.get("reachable"):
            try:
                probes = await asyncio.wait_for(project_probes(ctx, url), timeout=150)
            except Exception as e:
                probes = [{"scenario_id": "PROBES", "status": "ERROR", "details": f"{type(e).__name__}: {e}"}]
        else:
            probes = []
        result["project_probes"] = probes
        result["mismatches"] = find_mismatches(gt, probes)
        await b.close()

    g = result["ground_truth"]
    print("\n" + "=" * 90)
    print(f"URL: {url}")
    print(f"reachable={g.get('reachable')} final={g.get('final_url', '')} stack={g.get('stack', {})}")
    print(f"beacon_totals={g.get('beacon_totals', {})}")
    if g.get("error"):
        print(f"error: {g['error']}")
    print("GROUND TRUTH per interaction (tracked = a non-pageview event fired):")
    for k, v in (g.get("interactions") or {}).items():
        print(f"   {k:14} tracked={str(v.get('tracked')):5} "
              f"interaction_events={v.get('interaction_events')} pageviews={v.get('pageview_events')}")
    print("PROJECT PROBES:")
    for pr in result["project_probes"]:
        print(f"   [{pr['status']:6}] {pr['scenario_id']:32} {pr['details']}")
    print("MISMATCHES:", result["mismatches"] or "none")
    print("<ORACLE_JSON>")
    print(json.dumps(result, default=str))
    print("</ORACLE_JSON>")
    return result


async def main():
    urls = [a for a in sys.argv[1:] if a.strip()]
    if not urls:
        print(__doc__)
        print("ERROR: provide at least one URL, e.g.\n  python backend/tools/audit_oracle.py "
              "https://luma.enablementadobe.com/")
        return 2
    any_mismatch = False
    for url in urls:
        res = await run_one(url)
        if res.get("mismatches"):
            any_mismatch = True
    return 1 if any_mismatch else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()) or 0)
