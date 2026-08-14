"""Celery consumer for ``POST /api/run_audit``.

Runs page visits in the background with headless Chromium and records every
pipeline move in both Python logs and ``technical_details.run_audit_moves``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import nodriver as uc
from celery import Celery
from nodriver import cdp

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.cdp_slice.aep_catalog import launch_slice_keys
from core.audit.cdp_slice.runner import _cdp_control_metadata, _finalize_cdp_element_metadata
from core.deep_scan import resolve_url_list
from core.tag_platforms.base import platform_slice
from db.engine import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB

logger = logging.getLogger(__name__)

_BROKER = (
    os.getenv("AUDIT_CELERY_BROKER_URL")
    or os.getenv("REDIS_URL")
    or "redis://10.100.21.224:6379/7"
)
# Dedicated queue so foreign Docker/default ``celery`` workers cannot steal /run_audit tasks.
RUN_AUDIT_QUEUE = os.getenv("AUDIT_RUN_AUDIT_QUEUE", "run-audit").strip() or "run-audit"

app = Celery("tasks", broker=_BROKER)
app.conf.task_default_queue = RUN_AUDIT_QUEUE
app.conf.task_queues = None  # worker -Q decides; default route uses RUN_AUDIT_QUEUE
app.conf.task_routes = {
    "core.celery_audit_consumer.handle": {"queue": RUN_AUDIT_QUEUE},
    "core.celery_audit_consumer.handle_multiple_urls": {"queue": RUN_AUDIT_QUEUE},
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _headless_enabled() -> bool:
    return os.getenv("AUDIT_NODRIVER_HEADLESS", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _resolve_scope(req: Dict[str, Any]) -> List[str]:
    raw = req.get("interaction_scope")
    if isinstance(raw, list) and raw:
        return [str(k).strip() for k in raw if str(k).strip()]
    return list(launch_slice_keys())


def _env_float(name: str, default: float, *, minimum: float = 0.0) -> float:
    raw = (os.getenv(name) or "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        value = default
    return max(minimum, value)


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(minimum, value)


def _beacon_wait_s() -> float:
    # Full wait when traffic is seen; keep low so 67 interactions fit in ~2 minutes.
    return _env_float("AUDIT_RUN_AUDIT_BEACON_WAIT_S", 3, minimum=0.1)


def _beacon_miss_s() -> float:
    return _env_float("AUDIT_RUN_AUDIT_BEACON_MISS_S", 0.35, minimum=0.05)


def _progress_every() -> int:
    # Persist interaction progress every N keys (always log; always flush milestones).
    return _env_int("AUDIT_RUN_AUDIT_PROGRESS_EVERY", 5, minimum=1)


def _scenario_commit_every() -> int:
    return _env_int("AUDIT_RUN_AUDIT_SCENARIO_COMMIT_EVERY", 5, minimum=1)


def _append_move(
    audit_id: int,
    move: str,
    *,
    persist: bool = True,
    **details: Any,
) -> None:
    """Record a pipeline move (logs always; DB persist optional for speed)."""
    entry = {"at": _utc_now_iso(), "move": move, **details}
    logger.info(
        "run_audit move audit_id=%s move=%s details=%s",
        audit_id,
        move,
        {k: v for k, v in details.items() if k != "traceback"},
    )
    if not persist:
        return
    try:
        with get_db_session() as db:
            audit = db.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                return
            technical = dict(audit.technical_details or {})
            moves = list(technical.get("run_audit_moves") or [])
            moves.append(entry)
            # Cap retained moves so large scopes do not balloon the JSON column.
            technical["run_audit_moves"] = moves[-500:]
            technical["run_audit_last_move"] = entry
            technical["run_audit_last_progress_at"] = entry["at"]
            if "headless" in details:
                technical["run_audit_headless"] = bool(details["headless"])
            if "scope_count" in details:
                technical["run_audit_scope_count"] = details["scope_count"]
            if "url" in details and details.get("url"):
                technical["run_audit_current_url"] = details["url"]
            if "key" in details and details.get("key"):
                technical["run_audit_current_interaction"] = details["key"]
            audit.technical_details = technical
            if "total_n" in details and details.get("total_n") is not None:
                audit.total_scenarios = int(details["total_n"])
            if "passed" in details and details.get("passed") is not None:
                audit.passed_scenarios = int(details["passed"])
            db.add(audit)
            db.commit()
    except Exception as exc:
        logger.warning("run_audit move persist failed audit_id=%s move=%s err=%s", audit_id, move, exc)


def _hits_between(
    bucket: List[Dict[str, Any]],
    platform: Any,
    t0: float,
    t1: float,
) -> List[str]:
    """Tracking URLs whose capture time falls in [t0, t1)."""
    return [
        item["url"]
        for item in bucket
        if t0 <= item["time"] < t1 and platform.is_tracking(item["url"])
    ]


def _next_interaction_t(
    records: List[Dict[str, Any]],
    index: int,
    fallback: float,
) -> float:
    for rec in records[index + 1 :]:
        t = rec.get("t")
        if t is not None:
            return float(t)
    return fallback


async def _perform_control(tab, spec, selector, url):
    action = spec.action
    if action == "hover":
        return await cdp_runtime.hover_selector(tab, selector)
    if action == "fill":
        return await cdp_runtime.fill_selector(tab, selector, "test")
    if action == "fill_submit":
        return await cdp_runtime.fill_and_submit(tab, selector, "test")
    if action == "form":
        return await cdp_runtime.form_engage(tab, selector)
    if action == "scroll_h":
        return await cdp_runtime.horizontal_scroll(tab, selector)
    if action == "video":
        return await cdp_runtime.video_play(tab, selector)
    if action.startswith("gesture_"):
        return await cdp_runtime.run_gesture(tab, action, selector)
    return await cdp_runtime.click_selector(tab, selector)


async def _start_chromium(headless: bool) -> Any:
    """Start Chromium via nodriver; retry a few times on transient CDP attach failures."""
    browser = None
    browser_open_attempt = 0
    while browser is None and browser_open_attempt < 3:
        try:
            browser = await uc.start(headless=headless)
        except Exception as exc:
            browser_open_attempt += 1
            if browser_open_attempt < 3:
                await asyncio.sleep(2)
    return browser


async def visit_page(url, audit_id, scope, audit_type, scenario_offset):
    if url and "http" not in url:
        url = "https://" + url
    bucket: List[Dict[str, Any]] = []
    loop = asyncio.get_running_loop()

    def on_request(event):
        bucket.append({"time": loop.time(), "url": str(getattr(event.request, "url", "") or "")})

    platform = platform_slice(audit_type)
    specs = platform.specs(scope)
    headless = _headless_enabled()
    progress_every = _progress_every()
    commit_every = _scenario_commit_every()
    browser = None
    n = 0
    passed = 0
    _append_move(
        audit_id,
        "page_visit_start",
        url=url,
        audit_type=audit_type,
        scope_count=len(scope),
        specs_resolved=len(specs),
        headless=headless,
        scenario_offset=scenario_offset,
        beacon_wait_s=_beacon_wait_s(),
        beacon_miss_s=_beacon_miss_s(),
    )
    _append_move(audit_id, "chromium_launch_start", url=url, headless=headless)
    browser = await _start_chromium(headless)
    if browser is None:
        _append_move(
            audit_id,
            "chromium_launch_failed",
            url=url,
            headless=headless,
            error="chromium start failed after 3 attempts; skipping page",
        )
        _append_move(
            audit_id,
            "page_visit_skipped",
            url=url,
            attempted=0,
            passed=0,
            total_n=scenario_offset,
            headless=headless,
        )
        return 0, 0, scenario_offset
    try:
        _append_move(audit_id, "chromium_launch_ok", url=url, headless=headless)
        tab = await browser.get("about:blank")
        await tab.send(cdp.network.enable())
        tab.add_handler(cdp.network.RequestWillBeSent, on_request)
        _append_move(audit_id, "page_navigate_start", url=url)
        await tab.get(url)
        _append_move(audit_id, "page_navigate_ok", url=url)
        await cdp_runtime.warm_page_for_catalog(tab)
        records: List[Dict[str, Any]] = []
        for key in scope:
            spec = specs.get(key)
            if spec is None:
                _append_move(
                    audit_id,
                    "interaction_skipped_no_spec",
                    persist=False,
                    url=url,
                    key=key,
                    total_n=n + scenario_offset,
                    passed=passed,
                )
                continue
            _append_move(
                audit_id,
                "interaction_start",
                persist=False,
                url=url,
                key=key,
                action=spec.action,
                label=spec.label,
                total_n=n + scenario_offset,
                passed=passed,
            )
            if spec.action in ("page_load", "observe"):
                records.append({"key": key, "spec": spec, "t": loop.time(), "control": None})
            elif spec.action == "scroll":
                interaction_t = loop.time()
                await cdp_runtime.bounded_scroll(tab)
                records.append({"key": key, "spec": spec, "t": interaction_t, "control": None})
            elif spec.action == "scroll_h":
                interaction_t = loop.time()
                await cdp_runtime.horizontal_scroll(tab, spec.selector)
                records.append({"key": key, "spec": spec, "t": interaction_t, "control": None})
            else:
                if key == "button_click":
                    controls = await cdp_runtime.discover_buttons(tab)
                else:
                    controls = await cdp_runtime.discover_by_selector(
                        tab,
                        css_selector=spec.selector,
                        prefix=spec.key,
                        max_items=0,
                    )
                if not controls:
                    records.append({"key": key, "spec": spec, "t": None, "control": None})
                for control in controls:
                    interaction_t = loop.time()
                    selector = str(control.get("selector") or "")
                    await _perform_control(tab, spec, selector, url)
                    records.append({"key": key, "spec": spec, "t": interaction_t, "control": control})
                    await cdp_runtime.restore_url_if_needed(tab, url)
        await asyncio.sleep(_beacon_wait_s())
        t_end = loop.time()
        with get_db_session() as db:
            pending_commits = 0
            for i, rec in enumerate(records):
                spec = rec["spec"]
                key = rec["key"]
                if rec["t"] is None:
                    hits: List[str] = []
                else:
                    t1 = _next_interaction_t(records, i, t_end)
                    hits = _hits_between(bucket, platform, rec["t"], t1)
                n += 1
                if hits:
                    passed += 1
                status = "PASS" if hits else "FAIL"
                control = rec["control"]
                element_metadata = _finalize_cdp_element_metadata(
                    _cdp_control_metadata(control) if control else {"page_url": url, "control_label": url},
                    filter_key=key,
                    action=spec.action,
                )
                db.add(
                    AnalyticsPresenceScenarioDB(
                        audit_id=audit_id,
                        scenario_id=f"scenario_{scenario_offset + n}",
                        scenario_title=spec.label,
                        status=status,
                        source_url=url,
                        interaction_filter_key=key,
                        evidence=hits[:3],
                        element_metadata=element_metadata,
                    )
                )
                pending_commits += 1
                if pending_commits >= commit_every or status == "PASS":
                    db.commit()
                    pending_commits = 0
                should_persist = (
                    status == "PASS"
                    or n == 1
                    or n % progress_every == 0
                    or n == len(scope)
                )
                _append_move(
                    audit_id,
                    "interaction_done",
                    persist=should_persist,
                    url=url,
                    key=key,
                    status=status,
                    hit_count=len(hits),
                    total_n=scenario_offset + n,
                    passed=passed,
                )
            if pending_commits:
                db.commit()
    finally:
        if browser is not None:
            _append_move(audit_id, "chromium_close_start", url=url, headless=headless)
            await browser.aclose()
            _append_move(audit_id, "chromium_close_ok", url=url, headless=headless)
    _append_move(
        audit_id,
        "page_visit_done",
        url=url,
        attempted=n,
        passed=passed,
        total_n=scenario_offset + n,
        headless=headless,
    )
    return n, passed, scenario_offset + n


def finalize_audit(audit_id, total_n, total_passed):
    failed = max(0, int(total_n) - int(total_passed))
    if total_n <= 0:
        overall = "FAIL"
    elif failed == 0:
        overall = "PASS"
    elif total_passed == 0:
        overall = "FAIL"
    else:
        overall = "WARN"
    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None:
            audit.overall_status = overall
            audit.total_scenarios = total_n
            audit.passed_scenarios = total_passed
            audit.failed_scenarios = failed
            audit.health_score = int(100 * total_passed / total_n) if total_n else 0
            technical = dict(audit.technical_details or {})
            technical["run_audit_finished_at"] = _utc_now_iso()
            technical["run_audit_pipeline"] = "celery_audit_consumer"
            audit.technical_details = technical
            from models.base import utc_now
            from core.audit.website_menu_results import stamp_audit_duration

            audit.last_progress_at = utc_now()
            stamp_audit_duration(audit)
            db.add(audit)
        db.commit()
    _append_move(
        audit_id,
        "audit_finalize",
        total_n=total_n,
        passed=total_passed,
        overall_status=overall,
    )


async def visit(url, audit_id, scope, audit_type):
    try:
        n, passed, _ = await visit_page(url, audit_id, scope, audit_type, 0)
        finalize_audit(audit_id, n, passed)
    except Exception as exc:
        logger.exception("run_audit visit failed audit_id=%s url=%s", audit_id, url)
        _append_move(
            audit_id,
            "audit_failed",
            url=url,
            error=str(exc)[:500],
            overall_status="FAILED",
        )
        with get_db_session() as db:
            audit = db.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is not None and str(audit.overall_status or "").upper() in {
                "RUNNING",
                "PENDING",
                "",
            }:
                audit.overall_status = "FAILED"
                technical = dict(audit.technical_details or {})
                technical["run_audit_error"] = str(exc)[:1000]
                technical["run_audit_finished_at"] = _utc_now_iso()
                audit.technical_details = technical
                db.add(audit)
                db.commit()


async def run_multi(audit_id, req):
    try:
        urls = await resolve_url_list(req)
        scope = _resolve_scope(req)
        audit_type = req.get("audit_type") or (req.get("audit_types") or ["launch"])[0]
        _append_move(
            audit_id,
            "multi_url_start",
            url_count=len(urls),
            scope_count=len(scope),
            audit_type=audit_type,
            headless=_headless_enabled(),
            urls=urls[:20],
        )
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
    except Exception as exc:
        logger.exception("run_audit multi failed audit_id=%s", audit_id)
        _append_move(
            audit_id,
            "audit_failed",
            error=str(exc)[:500],
            overall_status="FAILED",
        )
        with get_db_session() as db:
            audit = db.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is not None and str(audit.overall_status or "").upper() in {
                "RUNNING",
                "PENDING",
                "",
            }:
                audit.overall_status = "FAILED"
                technical = dict(audit.technical_details or {})
                technical["run_audit_error"] = str(exc)[:1000]
                technical["run_audit_finished_at"] = _utc_now_iso()
                audit.technical_details = technical
                db.add(audit)
                db.commit()


def _run_async(coro):
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        loop = asyncio.WindowsProactorEventLoopPolicy().new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(coro)
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        loop.close()
        asyncio.set_event_loop(None)


@app.task
def handle(item):
    payload = json.loads(item) if isinstance(item, str) else item
    req = payload["request"]
    audit_id = int(payload["audit_id"])
    session_id = payload.get("audit_session_id")
    scope = _resolve_scope(req)
    audit_type = req.get("audit_type") or (req.get("audit_types") or ["launch"])[0]
    headless = _headless_enabled()
    logger.info(
        "run_audit handle received audit_id=%s session=%s url=%s scope=%s headless=%s scan_type=%s",
        audit_id,
        session_id,
        req.get("url"),
        len(scope),
        headless,
        req.get("scan_type"),
    )
    _append_move(
        audit_id,
        "task_handle_received",
        audit_session_id=session_id,
        url=req.get("url"),
        scope_count=len(scope),
        audit_type=audit_type,
        scan_type=req.get("scan_type"),
        headless=headless,
        endpoint="/api/run_audit",
    )
    _run_async(
        visit(
            req["url"],
            audit_id,
            scope,
            audit_type,
        )
    )


@app.task
def handle_multiple_urls(item):
    payload = json.loads(item) if isinstance(item, str) else item
    audit_id = int(payload["audit_id"])
    session_id = payload.get("audit_session_id")
    req = payload["request"]
    headless = _headless_enabled()
    logger.info(
        "run_audit handle_multiple_urls received audit_id=%s session=%s headless=%s scan_type=%s",
        audit_id,
        session_id,
        headless,
        req.get("scan_type"),
    )
    _append_move(
        audit_id,
        "task_handle_multiple_received",
        audit_session_id=session_id,
        scan_type=req.get("scan_type"),
        headless=headless,
        endpoint="/api/run_audit",
        has_urls=bool(req.get("urls")),
    )
    _run_async(run_multi(audit_id, req))
