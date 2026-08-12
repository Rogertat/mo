import asyncio
import json
import platform
import sys
from multiprocessing.managers import BaseManager
from pathlib import Path
from queue import Queue
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

q = Queue()


def get_queue():
    return q


BaseManager.register("get_queue", callable=get_queue)
manager = BaseManager(address=("127.0.0.1", 50017), authkey=b"queue")
Thread(target=manager.get_server().serve_forever, daemon=True).start()

import nodriver as uc
from nodriver import cdp

from core.audit.cdp_slice.aep_catalog import aep_specs_by_key
from database import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB

BUCKET = []
SPECS = aep_specs_by_key()


def on_request(event):
    BUCKET.append(str(getattr(event.request, "url", "") or ""))


def is_tracking(url, audit_type):
    u = url.lower()
    if audit_type == "aep_websdk":
        return "/ee/" in u and ("/interact" in u or "/collect" in u)
    if audit_type == "launch":
        return "/b/ss/" in u
    return "g/collect" in u or "/collect?" in u or u.endswith("/collect")


async def pick(tab, selector):
    nodes = await tab.query_selector_all(selector)
    for el in nodes or []:
        try:
            pos = await el.get_position()
        except Exception:
            continue
        if pos is None:
            continue
        if (getattr(pos, "width", 0) or 0) > 0 and (getattr(pos, "height", 0) or 0) > 0:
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
    browser = await uc.start()
    tab = await browser.get("about:blank")
    await tab.send(cdp.network.enable())
    tab.add_handler(cdp.network.RequestWillBeSent, on_request)
    await tab.get(url)
    with get_db_session() as db:
        n = 0
        passed = 0
        for key in scope:
            spec = SPECS.get(key)
            if spec is None:
                continue
            before = len(BUCKET)
            await act(tab, spec)
            await asyncio.sleep(2)
            hits = [u for u in BUCKET[before:] if is_tracking(u, audit_type)]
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


while True:
    handle(q.get())
