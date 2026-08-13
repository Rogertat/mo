import asyncio
import json
import platform
import sys
from datetime import datetime

import nodriver as uc
from celery import Celery
from nodriver import cdp

from core.deep_scan import resolve_url_list
from core.tag_platforms.base import platform_slice
from db.engine import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB

app = Celery("tasks", broker="redis://10.100.21.224:6379/7")


async def pick(tab, selector):
    nodes = await tab.query_selector_all(selector)
    for el in nodes or []:
        remote = await tab.send(cdp.dom.resolve_node(backend_node_id=el.backend_node_id))
        quads = await tab.send(cdp.dom.get_content_quads(object_id=remote.object_id))
        if not quads:
            continue
        left, top, right, _, _, bottom, _, _ = quads[0]
        if (right - left) > 0 and (bottom - top) > 0:
            return el
    return None


async def act(tab, spec):
    if spec.action in ("page_load", "observe"):
        return
    if spec.action in ("scroll", "scroll_h"):
        await tab.scroll_down()
        return
    el = await pick(tab, spec.selector)
    if el is None:
        return
    if spec.action == "hover":
        await el.mouse_move()
        return
    if spec.action in ("fill", "fill_submit", "form"):
        await el.send_keys("test")
        return
    await el.click()


async def visit_page(url, audit_id, scope, audit_type, scenario_offset):
    bucket = []

    def on_request(event):
        bucket.append(str(getattr(event.request, "url", "") or ""))

    platform = platform_slice(audit_type)
    specs = platform.specs(scope)
    browser = None
    n = 0
    passed = 0
    try:
        browser = await uc.start()
        tab = await browser.get("about:blank")
        await tab.send(cdp.network.enable())
        tab.add_handler(cdp.network.RequestWillBeSent, on_request)
        await tab.get(url)
        with get_db_session() as db:
            for key in scope:
                print(f"Processing scenario {key}, time: {datetime.now()}")
                spec = specs.get(key)
                if spec is None:
                    continue
                before = len(bucket)
                await act(tab, spec)
                await asyncio.sleep(2)
                hits = [u for u in bucket[before:] if platform.is_tracking(u)]
                n += 1
                if hits:
                    passed += 1
                db.add(
                    AnalyticsPresenceScenarioDB(
                        audit_id=audit_id,
                        scenario_id=f"scenario_{scenario_offset + n}",
                        scenario_title=spec.label,
                        status="PASS" if hits else "FAIL",
                        source_url=url,
                        interaction_filter_key=key,
                        evidence=hits[:3],
                    )
                )
            db.commit()
    finally:
        if browser is not None:
            await browser.aclose()
    return n, passed, scenario_offset + n


def finalize_audit(audit_id, total_n, total_passed):
    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None:
            audit.overall_status = "COMPLETED"
            audit.total_scenarios = total_n
            audit.passed_scenarios = total_passed
            audit.failed_scenarios = total_n - total_passed
            audit.health_score = int(100 * total_passed / total_n) if total_n else 0
            db.add(audit)
        db.commit()


async def visit(url, audit_id, scope, audit_type):
    n, passed, _ = await visit_page(url, audit_id, scope, audit_type, 0)
    finalize_audit(audit_id, n, passed)


async def run_multi(audit_id, req):
    urls = await resolve_url_list(req)
    scope = req["interaction_scope"]
    audit_type = req.get("audit_type") or req["audit_types"][0]
    scenario_offset = 0
    total_n = 0
    total_passed = 0
    for url in urls:
        n, passed, scenario_offset = await visit_page(
            url, audit_id, scope, audit_type, scenario_offset
        )
        total_n += n
        total_passed += passed
    finalize_audit(audit_id, total_n, total_passed)


def _run_async(coro):
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        loop = asyncio.WindowsProactorEventLoopPolicy().new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(coro)


@app.task
def handle(item):
    payload = json.loads(item)
    req = payload["request"]
    _run_async(
        visit(
            req["url"],
            payload["audit_id"],
            req["interaction_scope"],
            req["audit_type"],
        )
    )


@app.task
def handle_multiple_urls(item):
    payload = json.loads(item)
    _run_async(run_multi(payload["audit_id"], payload["request"]))
