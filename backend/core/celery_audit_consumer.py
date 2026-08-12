import asyncio
import json
import platform
import sys

import nodriver as uc
from celery import Celery
from nodriver import cdp

from core.tag_platforms.base import platform_slice
from db.engine import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from datetime import datetime

app = Celery("tasks", broker="redis://10.100.21.224:6379/7")

BUCKET = []


def on_request(event):
    BUCKET.append(str(getattr(event.request, "url", "") or ""))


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


async def visit(url, audit_id, scope, audit_type):
    slice = platform_slice(audit_type)
    specs = slice.specs(scope)
    browser = await uc.start()
    tab = await browser.get("about:blank")
    await tab.send(cdp.network.enable())
    tab.add_handler(cdp.network.RequestWillBeSent, on_request)
    await tab.get(url)
    with get_db_session() as db:
        n = 0
        passed = 0
        for key in scope:
            print(f"Processing scenario {key}, time: {datetime.now()}")
            spec = specs.get(key)
            if spec is None:
                continue
            before = len(BUCKET)
            await act(tab, spec)
            await asyncio.sleep(2)
            hits = [u for u in BUCKET[before:] if slice.is_tracking(u)]
            n += 1
            if hits:
                passed += 1
            db.add(
                AnalyticsPresenceScenarioDB(
                    audit_id=audit_id,
                    scenario_id=f"scenario_{n}",
                    scenario_title=spec.label,
                    status="PASS" if hits else "FAIL",
                    source_url=url,
                    interaction_filter_key=key,
                    evidence=hits[:3],
                )
            )
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None:
            audit.overall_status = "COMPLETED"
            audit.total_scenarios = n
            audit.passed_scenarios = passed
            audit.failed_scenarios = n - passed
            audit.health_score = int(100 * passed / n) if n else 0
            db.add(audit)
        db.commit()
    await browser.stop()


@app.task
def handle(item):
    payload = json.loads(item)
    req = payload["request"]
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        loop = asyncio.WindowsProactorEventLoopPolicy().new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(
        visit(
            req["url"],
            payload["audit_id"],
            req["interaction_scope"],
            req["audit_type"],
        )
    )
