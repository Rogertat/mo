"""Celery consumer for ``POST /api/run_audit``.

Runs page visits in the background with headless Chromium and records every
pipeline move in both Python logs and ``technical_details.run_audit_moves``.

When ``ENABLE_LOGS`` + ``INTERACTION_LOG`` are true, also writes per-run crawl
files under ``logs/main/<adobe|gtm|aep>_crawl/`` (summary + ``*_details.txt``)
for Launch, GTM, and AEP — same layout as durable Page Scan.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import nodriver as uc
from celery import Celery
from celery.exceptions import SoftTimeLimitExceeded
from celery.signals import after_setup_logger, after_setup_task_logger
from nodriver import cdp

# Ensure ENABLE_LOGS / INTERACTION_LOG / Redis URLs from backend/.env apply
# before broker resolution (audit-consumer is a separate Celery app).
from core.jobs.audit_task_config import load_backend_dotenv  # noqa: E402

load_backend_dotenv()

from core.audit.cdp_slice import runtime as cdp_runtime
from core.audit.cdp_slice.aep_catalog import launch_slice_keys
from core.audit.cdp_slice.runner import _cdp_control_metadata, _finalize_cdp_element_metadata
from core.audit.cdp_slice.stay_on_page import (
    click_staying_on_page,
    restore_timeout_s,
    stay_on_page_enabled,
)
from core.audit.cdp_slice.waits import bounded
from core.audit.coverage.stamp import stamp_live_progress_counters
from core.deep_scan import resolve_url_list
from core.platform.ids import normalize_platform_id
from core.tag_platforms.base import platform_slice
from db.engine import get_db_session
from models.analytics_presence import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from monitoring.logging_config import attach_celery_file_handler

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


class RunAuditCancelledError(Exception):
    """Cooperative stop when ``AuditOrchestrator`` marks the session cancelled."""


def _configure_run_audit_task_limits() -> None:
    from env_defaults import (
        env_audit_run_audit_multi_hard_time_limit_s,
        env_audit_run_audit_multi_soft_time_limit_s,
        env_audit_run_audit_single_hard_time_limit_s,
        env_audit_run_audit_single_soft_time_limit_s,
    )

    app.conf.task_annotations = {
        "core.celery_audit_consumer.handle": {
            "soft_time_limit": env_audit_run_audit_single_soft_time_limit_s(),
            "time_limit": env_audit_run_audit_single_hard_time_limit_s(),
        },
        "core.celery_audit_consumer.handle_multiple_urls": {
            "soft_time_limit": env_audit_run_audit_multi_soft_time_limit_s(),
            "time_limit": env_audit_run_audit_multi_hard_time_limit_s(),
        },
    }


_configure_run_audit_task_limits()


@after_setup_logger.connect
def _attach_consumer_celery_file_logger(logger=None, **_kwargs):
    attach_celery_file_handler(logger)


@after_setup_task_logger.connect
def _attach_consumer_celery_task_file_logger(logger=None, **_kwargs):
    attach_celery_file_handler(logger)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_run_audit_cancelled(audit_session_id: Optional[str]) -> bool:
    sid = str(audit_session_id or "").strip()
    if not sid:
        return False
    try:
        from core.audit.orchestrator import AuditOrchestrator

        return bool(AuditOrchestrator.is_audit_cancelled(sid))
    except Exception:
        return False


def _check_run_audit_cancelled(
    audit_id: int,
    audit_session_id: Optional[str],
    *,
    move: str = "audit_cancelled_cooperative",
) -> None:
    if not _is_run_audit_cancelled(audit_session_id):
        return
    _append_move(
        audit_id,
        move,
        audit_session_id=audit_session_id,
        overall_status="CANCELLED",
    )
    raise RunAuditCancelledError(str(audit_session_id or ""))


def _count_orphan_audit_chrome_roots() -> int:
    """Count nodriver headless Chrome root processes (``uc_*`` temp profiles)."""
    if platform.system() != "Windows":
        return 0
    try:
        import json as _json
        import re as _re
        import subprocess as _subprocess

        ps = (
            "Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" "
            "| Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress"
        )
        out = _subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            errors="replace",
        )
        raw = _json.loads(out)
        if isinstance(raw, dict):
            raw = [raw]
        audit_re = _re.compile(r"\\Temp\\uc_", _re.I)
        return sum(
            1
            for row in raw
            if audit_re.search(str(row.get("CommandLine") or ""))
            and "--type=" not in str(row.get("CommandLine") or "")
        )
    except Exception as exc:
        logger.debug("orphan chrome count skipped: %s", exc)
        return -1


def _sweep_orphan_audit_chromes() -> int:
    """Kill nodriver ``uc_*`` Chrome root trees. Returns roots killed."""
    if platform.system() != "Windows":
        return 0
    try:
        import json as _json
        import re as _re
        import subprocess as _subprocess

        ps = (
            "Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" "
            "| Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress"
        )
        out = _subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            errors="replace",
        )
        raw = _json.loads(out)
        if isinstance(raw, dict):
            raw = [raw]
        audit_re = _re.compile(r"\\Temp\\uc_", _re.I)
        root_pids = [
            int(row["ProcessId"])
            for row in raw
            if audit_re.search(str(row.get("CommandLine") or ""))
            and "--type=" not in str(row.get("CommandLine") or "")
            and row.get("ProcessId") is not None
        ]
        for pid in root_pids:
            _subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=_subprocess.DEVNULL,
                stderr=_subprocess.DEVNULL,
                check=False,
            )
        return len(root_pids)
    except Exception as exc:
        logger.warning("orphan chrome sweep failed: %s", exc)
        return 0


def _stamp_run_audit_teardown_status(
    audit_id: int,
    *,
    audit_session_id: Optional[str] = None,
) -> None:
    orphans_before = _count_orphan_audit_chrome_roots()
    swept = 0
    try:
        from env_defaults import env_audit_run_audit_sweep_orphan_chrome

        if orphans_before > 0 and env_audit_run_audit_sweep_orphan_chrome():
            swept = _sweep_orphan_audit_chromes()
    except Exception:
        pass
    orphans_after = _count_orphan_audit_chrome_roots()
    _append_move(
        audit_id,
        "run_audit_teardown_status",
        audit_session_id=audit_session_id,
        orphan_chrome_roots_before=orphans_before,
        orphan_chrome_roots_after=orphans_after,
        orphan_chrome_swept=swept,
        worker_released=True,
    )
    if orphans_after > 0:
        logger.warning(
            "run_audit finished with orphan audit Chrome roots=%s audit_id=%s",
            orphans_after,
            audit_id,
        )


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
    return _env_float("AUDIT_RUN_AUDIT_BEACON_WAIT_S", 0.7, minimum=0.1)


def _beacon_miss_s() -> float:
    return _env_float("AUDIT_RUN_AUDIT_BEACON_MISS_S", 0.35, minimum=0.05)


def _page_load_wait_s() -> float:
    """Wait window after navigate for Page View evidence (longer than click miss).

    Citibank / Launch + Alloy often send the first ``/ee/.../interact`` Page View
    several seconds after ``tab.get`` (redirect, consent, library load). 2s is too short.
    """
    return _env_float("AUDIT_RUN_AUDIT_PAGE_LOAD_WAIT_S", 6.0, minimum=0.5)


def _page_parallel_cap() -> int:
    """1 = sequential (flag off). >1 = in-flight Chromium cap for run_multi."""
    try:
        from core.audit.cdp_slice.page_parallel import (
            page_parallel_enabled,
            page_parallel_n,
        )

        if not page_parallel_enabled():
            return 1
        return max(1, int(page_parallel_n()))
    except Exception:
        return 1


def _progress_every() -> int:
    # Persist interaction progress every N keys (always log; always flush milestones).
    return _env_int("AUDIT_RUN_AUDIT_PROGRESS_EVERY", 5, minimum=1)


def _scenario_commit_every() -> int:
    return _env_int("AUDIT_RUN_AUDIT_SCENARIO_COMMIT_EVERY", 5, minimum=1)


def _query_param(url: str, key: str) -> str:
    try:
        from urllib.parse import parse_qs, urlparse

        values = parse_qs(urlparse(str(url or "")).query).get(key) or []
        return str(values[0] or "").strip() if values else ""
    except Exception:
        return ""


def _beacon_record(
    url: str,
    body: str = "",
    *,
    cdp_request_id: str = "",
    has_post_data: bool = False,
) -> Dict[str, Any]:
    """Normalize a captured network hit for later classification."""
    url_text = str(url or "")
    body_text = str(body or "")
    return {
        "url": url_text,
        "body": body_text,
        "t": time.monotonic(),
        "request_id": _query_param(url_text, "requestId"),
        "config_id": _query_param(url_text, "configId"),
        "cdp_request_id": str(cdp_request_id or ""),
        "has_post_data": bool(has_post_data),
        "body_unavailable": bool(has_post_data and not body_text.strip()),
    }


def _hit_urls(hits: List[Dict[str, Any]]) -> List[str]:
    return [str(h.get("url") or "") for h in hits if str(h.get("url") or "").strip()]


def _classify_hit(platform_id: str, hit: Dict[str, Any]) -> str:
    from core.audit.cdp_slice.beacon import classify_beacon_kind

    return classify_beacon_kind(
        platform_id,
        str(hit.get("url") or ""),
        str(hit.get("body") or ""),
    )


def _prefer_kind_for_key(key: str, action: str) -> str:
    """Which beacon kind this interaction should accept as PASS evidence."""
    key_l = str(key or "").strip().lower()
    action_l = str(action or "").strip().lower()
    if key_l in {"page_load", "page_view"} or action_l == "page_load":
        return "page_view"
    if "scroll" in key_l or action_l in {"scroll", "scroll_h"}:
        return "scroll"
    if action_l == "observe":
        return "any"
    if action_l == "hover" or key_l.startswith("hover") or key_l == "tooltip":
        return "interaction"
    if action_l == "video" or key_l == "video_play_pause":
        return "interaction"
    if action_l in {"form", "fill_submit"} or key_l in {
        "form",
        "search",
        "login",
        "signup",
    }:
        return "form"
    # Clicks / nav / fill: require interaction evidence, not destination page_view alone.
    return "click"


def _filter_hits_for_prefer(
    platform_id: str,
    hits: List[Dict[str, Any]],
    prefer: str,
) -> List[Dict[str, Any]]:
    """Select hits that satisfy the preferred beacon kind for an interaction."""
    from core.audit.cdp_slice.beacon import (
        is_form_or_search_beacon,
        is_interaction_beacon,
    )

    if prefer == "any":
        return list(hits)
    matched: List[Dict[str, Any]] = []
    for hit in hits:
        url = str(hit.get("url") or "")
        body = str(hit.get("body") or "")
        kind = _classify_hit(platform_id, hit)
        if prefer == "page_view" and kind == "page_view":
            matched.append(hit)
        elif prefer == "scroll" and kind == "scroll":
            matched.append(hit)
        elif prefer == "click" and kind == "click":
            # Destination page_view alone must not PASS a click/CTA row.
            matched.append(hit)
        elif prefer == "interaction" and is_interaction_beacon(platform_id, url, body):
            matched.append(hit)
        elif prefer == "form" and is_form_or_search_beacon(platform_id, url, body):
            matched.append(hit)
    if matched:
        return matched
    # Fallback for page_view when POST body was empty (URL-only CDP capture):
    # accept platform tracking that is not clearly click/scroll/identity.
    # Click/scroll/interaction must still require a real kind (no URL-only PASS).
    if prefer == "page_view":
        return [
            h
            for h in hits
            if _classify_hit(platform_id, h) in {"page_view", "other"}
        ]
    return []


def _select_preferred_hits(
    platform: Any,
    platform_id: str,
    bucket: List[Dict[str, Any]],
    since: int,
    prefer: str,
) -> List[Dict[str, Any]]:
    raw = [
        h
        for h in bucket[since:]
        if platform.is_tracking(str(h.get("url") or ""))
    ]
    return _filter_hits_for_prefer(platform_id, raw, prefer)


def _merge_beacon(bucket: List[Dict[str, Any]], rec: Dict[str, Any]) -> None:
    url = str(rec.get("url") or "")
    body = str(rec.get("body") or "")
    rid = str(rec.get("request_id") or "")
    cdp_rid = str(rec.get("cdp_request_id") or "")
    for existing in bucket:
        if rid and str(existing.get("request_id") or "") == rid:
            if body and not str(existing.get("body") or ""):
                existing["body"] = body
            if cdp_rid and not str(existing.get("cdp_request_id") or ""):
                existing["cdp_request_id"] = cdp_rid
            return
        if cdp_rid and str(existing.get("cdp_request_id") or "") == cdp_rid:
            if body and not str(existing.get("body") or ""):
                existing["body"] = body
            return
        if str(existing.get("url") or "") == url:
            existing_body = str(existing.get("body") or "")
            if existing_body == body:
                return
            existing_rid = str(existing.get("request_id") or "")
            # CDP empty-body + hook-filled twin for the same Edge URL.
            if (body and not existing_body) or (not body and existing_body):
                if not rid or not existing_rid or rid == existing_rid:
                    if body and not existing_body:
                        existing["body"] = body
                    if cdp_rid and not str(existing.get("cdp_request_id") or ""):
                        existing["cdp_request_id"] = cdp_rid
                    return
    bucket.append(rec)


async def _fill_missing_post_data(tab: Any, bucket: List[Dict[str, Any]]) -> int:
    """Recover CDP POST bodies Chrome omitted from RequestWillBeSent."""
    try:
        from core.browser.cdp_network_collector import fill_missing_post_data

        return int(await fill_missing_post_data(tab, bucket, timeout_s=2.0) or 0)
    except Exception:
        return 0


def _hit_id(hit: Dict[str, Any]) -> str:
    rid = str(hit.get("request_id") or "").strip()
    if rid:
        return f"rid:{rid}"
    cdp_rid = str(hit.get("cdp_request_id") or "").strip()
    if cdp_rid:
        return f"cdp:{cdp_rid}"
    url = str(hit.get("url") or "")
    body = str(hit.get("body") or "")
    return f"url:{url}|blen:{len(body)}"


def _scenario_status(*, exercised: bool, hits: List[Dict[str, Any]]) -> str:
    if not exercised:
        return "INFO"
    return "PASS" if hits else "FAIL"


def _window_tracking_hits(
    platform: Any,
    bucket: List[Dict[str, Any]],
    since: int,
) -> List[Dict[str, Any]]:
    return [
        h
        for h in bucket[since:]
        if platform.is_tracking(str(h.get("url") or ""))
    ]


def _format_window_hits(platform_id: str, hits: List[Dict[str, Any]]) -> str:
    if not hits:
        return "NONE"
    parts: List[str] = []
    for hit in hits[:8]:
        url = str(hit.get("url") or "")
        kind = _classify_hit(platform_id, hit)
        body_len = len(str(hit.get("body") or ""))
        parts.append(f"{url[:140]} kind={kind} body_len={body_len}")
    extra = f" (+{len(hits) - 8} more)" if len(hits) > 8 else ""
    return " || ".join(parts) + extra


async def _drain_js_beacons(tab: Any, bucket: List[Dict[str, Any]]) -> int:
    """Pull sendBeacon/fetch bodies the CDP RequestWillBeSent hook often misses."""
    added = 0
    try:
        raw = await tab.evaluate(
            "JSON.stringify(window.__cdpAuditBeaconCapture || [])"
        )
        await tab.evaluate("window.__cdpAuditBeaconCapture = []; true;")
    except Exception:
        return 0
    if not isinstance(raw, str):
        return 0
    try:
        items = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    if not isinstance(items, list):
        return 0
    before = len(bucket)
    for item in items:
        if not isinstance(item, dict):
            continue
        rec = _beacon_record(str(item.get("url") or ""), str(item.get("body") or ""))
        _merge_beacon(bucket, rec)
    return max(0, len(bucket) - before)


def _ordered_scope(scope: List[str]) -> List[str]:
    """Evaluate page_load first so load-time Page View is not checked too late."""
    keys = [str(k).strip() for k in (scope or []) if str(k).strip()]
    if "page_load" not in keys:
        return keys
    return ["page_load"] + [k for k in keys if k != "page_load"]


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
            if not technical.get("run_audit_started_at"):
                technical["run_audit_started_at"] = entry["at"]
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


def _stamp_run_audit_page_progress(
    *,
    audit_id: Optional[int],
    audit_session_id: Optional[str],
    total_urls: int,
    completed_urls: int,
    discovered_urls: Optional[List[str]] = None,
    current_url_index: Optional[int] = None,
    current_page_total_interactions: Optional[int] = None,
    current_page_completed_interactions: Optional[int] = None,
) -> None:
    """Persist URL counters so /status can drive the Progress page card.

    ``celery_audit_consumer`` historically only wrote ``run_audit_moves``; the
    status poller reads ``evidence_summary.total_urls`` / ``completed_urls``.
    Failures here must never abort the audit.
    """
    if not audit_id and not audit_session_id:
        return
    try:
        total_n = max(1, int(total_urls or 0))
        completed_n = max(0, min(int(completed_urls or 0), total_n))
        if completed_n >= total_n:
            activity = f"Completed {completed_n}/{total_n} pages"
        elif completed_n <= 0:
            activity = f"Checking page 1/{total_n}"
        else:
            activity = f"Checking pages {completed_n}/{total_n}"
        stamp_live_progress_counters(
            audit_id=audit_id,
            audit_session_id=str(audit_session_id or ""),
            total_urls=total_n,
            completed_urls=completed_n,
            current_activity=activity,
            discovered_urls=discovered_urls,
            discovery_source="celery_audit_consumer",
            current_url_index=current_url_index,
            current_page_total_interactions=current_page_total_interactions,
            current_page_completed_interactions=current_page_completed_interactions,
        )
    except Exception as exc:
        logger.debug(
            "run_audit progress stamp skipped audit_id=%s: %s",
            audit_id,
            exc,
        )


def _resolve_audit_type(raw: Any) -> str:
    """Normalize Launch / GTM / AEP so crawl files land in the right folder."""
    return normalize_platform_id(str(raw or "launch"))


def _project_id_from_req(req: Optional[Dict[str, Any]]) -> Optional[int]:
    if not isinstance(req, dict):
        return None
    try:
        pid = req.get("project_id")
        return int(pid) if pid is not None else None
    except (TypeError, ValueError):
        return None


def _start_crawl_logging(
    *,
    audit_session_id: Optional[str],
    audit_type: str,
    project_id: Optional[int] = None,
    initial_url: Optional[str] = None,
    audit_id: Optional[int] = None,
) -> None:
    """Open ``logs/main/<platform>_crawl`` summary + detail files for this run."""
    if not audit_session_id:
        return
    try:
        from core.audit.logger import AuditLogger
        from core.interaction.detection_logger import (
            get_interaction_detection_run,
            start_interaction_detection_run,
        )

        platform_id = _resolve_audit_type(audit_type)
        # AuditLogger writes audit_*.txt under the same crawl folder.
        AuditLogger(
            audit_session_id,
            project_id,
            audit_type=platform_id,
        )
        if get_interaction_detection_run(audit_session_id) is None:
            start_interaction_detection_run(
                audit_session_id,
                platform_id,
                project_id=project_id,
                initial_url=initial_url,
            )
        run = get_interaction_detection_run(audit_session_id)
        if run is not None:
            run.line(
                f"run_audit consumer crawl log started "
                f"platform={platform_id} pipeline=celery_audit_consumer"
            )
            if audit_id is not None:
                _stamp_crawl_log_paths(int(audit_id), run)
    except Exception as exc:
        logger.debug("crawl logging start skipped: %s", exc)


def _stamp_crawl_log_paths(audit_id: int, run: Any) -> None:
    """Persist crawl log paths on the audit row for easy discovery."""
    try:
        summary = getattr(run, "file_path", None)
        detail = getattr(run, "detail_path", None)
        with get_db_session() as db:
            audit = db.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                return
            technical = dict(audit.technical_details or {})
            if summary is not None:
                technical["crawl_log_summary"] = str(summary)
            if detail is not None:
                technical["crawl_log_detail"] = str(detail)
            technical["crawl_log_pipeline"] = "celery_audit_consumer"
            audit.technical_details = technical
            db.add(audit)
            db.commit()
    except Exception as exc:
        logger.debug("crawl log path stamp skipped: %s", exc)


def _end_crawl_logging(
    audit_session_id: Optional[str],
    **summary: Any,
) -> None:
    if not audit_session_id:
        return
    try:
        from core.interaction.detection_logger import end_interaction_detection_run

        end_interaction_detection_run(audit_session_id, **summary)
    except Exception as exc:
        logger.debug("crawl logging end skipped: %s", exc)


def _crawl_run(audit_session_id: Optional[str]) -> Any:
    if not audit_session_id:
        return None
    try:
        from core.interaction.detection_logger import get_interaction_detection_run

        return get_interaction_detection_run(audit_session_id)
    except Exception:
        return None


def _log_page_start(
    audit_session_id: Optional[str],
    url: str,
    *,
    url_index: Optional[int] = None,
    total_urls: Optional[int] = None,
    audit_type: str = "launch",
) -> None:
    run = _crawl_run(audit_session_id)
    if run is None:
        return
    try:
        run.url_start(
            url,
            url_index=url_index,
            total_urls=total_urls,
            engine_label=f"celery_audit_consumer/{_resolve_audit_type(audit_type)}",
        )
        run.stage(url, "page_visit", "started")
    except Exception:
        pass


def _log_interaction_result(
    audit_session_id: Optional[str],
    *,
    url: str,
    key: str,
    action: str,
    label: str,
    index: int,
    status: str,
    hits: List[str],
    selector: Optional[str] = None,
    duration_s: Optional[float] = None,
    note: Optional[str] = None,
    window: Optional[str] = None,
) -> None:
    """Write one ATTEMPT line + beacon URLs into the platform crawl detail file."""
    run = _crawl_run(audit_session_id)
    if run is None:
        return
    try:
        outcome = "ok"
        status_u = str(status).upper()
        if status_u == "PASS":
            outcome = "ok"
        elif status_u == "INFO":
            outcome = "skip"
        else:
            outcome = "miss"
        tracking = "NONE"
        if hits:
            # Keep a few beacon URLs so Page View / click diagnosis is visible in the log.
            tracking = " | ".join(str(h)[:180] for h in hits[:3])
        run.interaction_attempt(
            url=url,
            stage="run_audit",
            action=action or "observe",
            label=label or key,
            index=index,
            outcome=outcome,
            duration_s=duration_s,
            selector=selector,
            tracking=tracking,
            note=note,
            interaction_type=key,
        )
        if hits:
            run.detail_line(
                f"BEACONS [{key}] count={len(hits)} "
                + " || ".join(str(h)[:220] for h in hits[:5])
            )
        if window:
            run.detail_line(f"WINDOW [{key}] {str(window)[:1200]}")
    except Exception:
        pass


def _log_page_done(
    audit_session_id: Optional[str],
    url: str,
    *,
    scenarios: Optional[List[Dict[str, Any]]] = None,
    attempted: int = 0,
    passed: int = 0,
) -> None:
    run = _crawl_run(audit_session_id)
    if run is None:
        return
    try:
        run.stage(
            url,
            "page_visit",
            "completed",
            interaction_count=attempted,
        )
        if scenarios:
            run.page_interaction_rollup(url, scenarios=scenarios)
        run.line(f"page done attempted={attempted} passed={passed} | {url}")
    except Exception:
        pass


def _hits_between(
    bucket: List[Dict[str, Any]],
    platform: Any,
    t0: float,
    t1: float,
) -> List[str]:
    """Tracking URLs whose capture time falls in [t0, t1)."""
    return [
        str(item.get("url") or "")
        for item in bucket
        if t0 <= float(item.get("t") or 0) < t1 and platform.is_tracking(str(item.get("url") or ""))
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


async def _perform_control(tab, spec, selector: str, url: str):
    """Exercise one CDP-discovered control (develop branch interaction path)."""
    action = str(getattr(spec, "action", "") or "")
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


async def _wait_for_tracking(
    platform: Any,
    platform_id: str,
    bucket: List[Dict[str, Any]],
    before: int,
    *,
    prefer: str = "any",
    wait_s: Optional[float] = None,
    miss_s: Optional[float] = None,
    tab: Any = None,
) -> List[Dict[str, Any]]:
    """Poll captured hits; exit early only when no platform traffic appears.

    If any Edge/GA/``/b/ss/`` hit is seen, wait the full beacon window so Alloy
    (and GTM/Launch after CMP) can deliver the preferred kind.
    """
    wait = _beacon_wait_s() if wait_s is None else float(wait_s)
    miss = _beacon_miss_s() if miss_s is None else float(miss_s)
    try:
        from core.audit.cdp_slice.fast_probes import effective_miss_s

        miss = effective_miss_s(miss)
    except Exception:
        pass
    wait = max(0.05, wait)
    miss = max(0.05, miss)
    loop = asyncio.get_running_loop()
    start = loop.time()

    async def _drain() -> None:
        if tab is None:
            return
        await _drain_js_beacons(tab, bucket)
        await _fill_missing_post_data(tab, bucket)

    async def _preferred() -> List[Dict[str, Any]]:
        await _drain()
        return _select_preferred_hits(platform, platform_id, bucket, before, prefer)

    while True:
        hits = await _preferred()
        if hits:
            await asyncio.sleep(min(0.12, wait))
            return await _preferred()
        elapsed = loop.time() - start
        saw_platform = bool(_window_tracking_hits(platform, bucket, before))
        if elapsed >= wait:
            return []
        if elapsed >= miss and not saw_platform:
            return []
        await asyncio.sleep(0.05)


async def _is_visible(tab, el) -> bool:
    try:
        remote = await tab.send(cdp.dom.resolve_node(backend_node_id=el.backend_node_id))
        quads = await tab.send(cdp.dom.get_content_quads(object_id=remote.object_id))
    except Exception:
        return False
    if not quads:
        return False
    left, top, right, _, _, bottom, _, _ = quads[0]
    return (right - left) > 0 and (bottom - top) > 0


async def _pick_nodes(tab, selector):
    try:
        nodes = await tab.query_selector_all(selector)
    except Exception as exc:
        logger.debug("query_selector_all failed selector=%s err=%s", selector[:120], exc)
        return None
    for el in nodes or []:
        if await _is_visible(tab, el):
            return el
    return None


async def pick(tab, selector):
    bound = False
    timeout_s = 8.0
    try:
        from core.audit.cdp_slice.stay_on_page import pick_timeout_s, stay_on_page_enabled

        bound = bool(stay_on_page_enabled())
        timeout_s = float(pick_timeout_s())
    except Exception:
        bound = False
    if bound:
        from core.audit.cdp_slice.waits import bounded

        return await bounded(
            _pick_nodes(tab, selector),
            timeout_s,
            label="pick",
            on_timeout="none",
        )
    return await _pick_nodes(tab, selector)


def _is_page_level_spec(spec) -> bool:
    action = str(getattr(spec, "action", "") or "")
    selector = str(getattr(spec, "selector", "") or "").strip().lower()
    if action in {"page_load", "scroll"}:
        return True
    return selector in {"body", "html", ""}


async def _snapshot_shared_tag_controls(tab, selector: str) -> List[Dict[str, Any]]:
    from core.audit.shared_tag import parse_snapshot, snapshot_visible_js

    try:
        raw = await tab.evaluate(snapshot_visible_js(selector))
    except Exception:
        return []
    return parse_snapshot(raw)


def _spec_with_selector(spec, selector: str):
    sel = str(selector or "").strip()
    if not sel:
        return spec
    try:
        from dataclasses import replace

        return replace(spec, selector=sel)
    except TypeError:
        return spec


def _plan_shared_tag_probes(spec, sibling_controls: List[Dict[str, Any]]) -> List[Optional[Dict[str, Any]]]:
    """One representative per component family (all discrete interaction types)."""
    if _is_page_level_spec(spec) or not sibling_controls:
        return [None]
    from core.audit.shared_tag import choose_probe_control, probe_family_cap

    probes = choose_probe_control(sibling_controls, probe_cap=probe_family_cap())
    if not probes:
        return [None]
    return [dict(probe) for probe in probes if isinstance(probe, dict)]


async def act(tab, spec) -> Dict[str, Any]:
    """Exercise one catalog control. Returns exercised/reason for SKIP vs FAIL."""
    from core.audit.cdp_slice import runtime as cdp_runtime

    action = str(getattr(spec, "action", "") or "")
    selector = str(getattr(spec, "selector", "") or "")
    key = str(getattr(spec, "key", "") or "")
    try:
        if action == "page_load":
            return {"exercised": True, "reason": "page_load"}
        if action == "observe":
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            await cdp_runtime.observe_selector(tab, selector)
            return {"exercised": True, "reason": "observe"}
        if action == "scroll":
            await tab.scroll_down()
            return {"exercised": True, "reason": "scroll"}
        if action == "scroll_h":
            await cdp_runtime.horizontal_scroll(tab, selector)
            return {"exercised": True, "reason": "scroll"}
        if action.startswith("gesture_"):
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            ok = await cdp_runtime.run_gesture(tab, action, selector)
            return {"exercised": bool(ok), "reason": "ok" if ok else "no_control"}
        if action == "video":
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            ok = await cdp_runtime.video_play(tab, selector)
            return {"exercised": bool(ok), "reason": "ok" if ok else "no_control"}
        if action == "file":
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            import tempfile

            with tempfile.NamedTemporaryFile(
                suffix=".txt", delete=False, mode="w", encoding="utf-8"
            ) as handle:
                handle.write("audit-file-upload")
                temp_path = handle.name
            ok = await cdp_runtime.set_file_input(tab, selector, temp_path)
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            if not ok:
                return {"exercised": False, "reason": "skipped_action"}
            return {"exercised": True, "reason": "file"}
        if action == "fill_submit":
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            ok = await cdp_runtime.fill_and_submit(tab, selector, "test")
            return {"exercised": bool(ok), "reason": "ok" if ok else "no_control"}
        if action == "form" or key in {"login", "signup"}:
            if not selector or await pick(tab, selector) is None:
                return {"exercised": False, "reason": "no_control"}
            ok = await cdp_runtime.form_engage(tab, selector)
            return {"exercised": bool(ok), "reason": "ok" if ok else "no_control"}
        if stay_on_page_enabled() and action not in {"hover", "fill"}:
            if not selector:
                return {"exercised": False, "reason": "no_control"}
            ok = await click_staying_on_page(tab, selector)
            return {"exercised": bool(ok), "reason": "click" if ok else "no_control"}
        el = await pick(tab, selector)
        if el is None:
            return {"exercised": False, "reason": "no_control"}
        if action == "hover":
            try:
                await cdp_runtime.hover_selector(tab, selector)
            except Exception:
                await el.mouse_move()
            return {"exercised": True, "reason": "hover"}
        if action in ("fill",):
            await el.send_keys("test")
            return {"exercised": True, "reason": "fill"}
        await el.click()
        return {"exercised": True, "reason": "click"}
    except Exception as exc:
        # Keep the page scan moving when a single selector/action fails.
        logger.warning(
            "interaction act failed key=%s action=%s err=%s",
            key,
            action,
            exc,
        )
        return {"exercised": False, "reason": "act_error"}


async def _detect_block_from_tab(tab: Any) -> Any:
    from core.interaction.block_detection import BlockResult, classify_block

    title = ""
    body_text = ""
    try:
        raw_title = await tab.evaluate("document.title || ''")
        title = str(raw_title or "")
    except Exception:
        title = ""
    try:
        raw_body = await tab.evaluate(
            "(document.body ? document.body.innerText : '').slice(0, 4000)"
        )
        body_text = str(raw_body or "")
    except Exception:
        body_text = ""
    try:
        return classify_block(title=title, body_text=body_text)
    except Exception:
        return BlockResult(False)


async def _restore_url_unbounded(tab: Any, url: str) -> None:
    await cdp_runtime.restore_url_if_needed(tab, url)


async def _restore_url(tab: Any, url: str) -> None:
    if stay_on_page_enabled():
        await bounded(
            _restore_url_unbounded(tab, url),
            restore_timeout_s(),
            label="restore_url",
            on_timeout="none",
        )
        return
    await _restore_url_unbounded(tab, url)


async def _start_chromium(headless: bool) -> Any:
    """Start Chromium via nodriver; retry a few times on transient CDP attach failures."""
    browser = None
    browser_open_attempt = 0
    while browser is None and browser_open_attempt < 3:
        try:
            browser = await uc.start(headless=headless)
        except Exception as exc:
            browser_open_attempt += 1
            logger.warning(
                "chromium start attempt %s failed: %s",
                browser_open_attempt,
                exc,
            )
            if browser_open_attempt < 3:
                await asyncio.sleep(2)
    return browser


async def visit_page(
    url,
    audit_id,
    scope,
    audit_type,
    scenario_offset,
    *,
    audit_session_id: Optional[str] = None,
    url_index: Optional[int] = None,
    total_urls: Optional[int] = None,
):
    bucket: List[Dict[str, Any]] = []

    def on_request(event):
        request = getattr(event, "request", None)
        req_url = str(getattr(request, "url", "") or "")
        body = str(
            getattr(request, "post_data", None)
            or getattr(request, "postData", None)
            or ""
        )
        cdp_rid = str(
            getattr(event, "request_id", "")
            or getattr(event, "requestId", "")
            or ""
        )
        has_post = False
        if request is not None:
            has_post = bool(
                getattr(request, "has_post_data", False)
                or getattr(request, "hasPostData", False)
            )
        _merge_beacon(
            bucket,
            _beacon_record(
                req_url,
                body,
                cdp_request_id=cdp_rid,
                has_post_data=has_post,
            ),
        )

    platform_id = _resolve_audit_type(audit_type)
    platform = platform_slice(platform_id)
    ordered_keys = _ordered_scope(scope)
    specs = platform.specs(ordered_keys)
    headless = _headless_enabled()
    progress_every = _progress_every()
    commit_every = _scenario_commit_every()
    browser = None
    n = 0
    passed = 0
    page_scenarios: List[Dict[str, Any]] = []
    page_load_hits: Optional[List[Dict[str, Any]]] = None
    page_load_duration_s = 0.0
    navigate_before = 0
    _log_page_start(
        audit_session_id,
        url,
        url_index=url_index,
        total_urls=total_urls,
        audit_type=platform_id,
    )
    stay_on_page = False
    try:
        from core.audit.cdp_slice.stay_on_page import stay_on_page_enabled

        stay_on_page = bool(stay_on_page_enabled())
    except Exception:
        stay_on_page = False
    _append_move(
        audit_id,
        "page_visit_start",
        url=url,
        audit_type=platform_id,
        scope_count=len(scope),
        specs_resolved=len(specs),
        headless=headless,
        scenario_offset=scenario_offset,
        beacon_wait_s=_beacon_wait_s(),
        beacon_miss_s=_beacon_miss_s(),
        page_load_wait_s=_page_load_wait_s(),
        stay_on_page=stay_on_page,
    )
    _check_run_audit_cancelled(audit_id, audit_session_id, move="page_visit_cancelled")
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
        _log_page_done(
            audit_session_id,
            url,
            scenarios=page_scenarios,
            attempted=0,
            passed=0,
        )
        return 0, 0, scenario_offset
    try:
        _append_move(audit_id, "chromium_launch_ok", url=url, headless=headless)
        tab = await browser.get("about:blank")
        try:
            from core.audit.cdp_slice.stay_on_page import bind_diagnose_tab

            tab = bind_diagnose_tab(tab)
        except Exception:
            pass
        await tab.send(cdp.network.enable())
        tab.add_handler(cdp.network.RequestWillBeSent, on_request)
        try:
            from core.audit.sendbeacon_hook import FETCH_HOOK, SENDBEACON_HOOK

            hook_src = "\n".join([SENDBEACON_HOOK, FETCH_HOOK])
            await tab.send(cdp.page.add_script_to_evaluate_on_new_document(source=hook_src))
        except Exception as exc:
            logger.debug("beacon hooks install skipped: %s", exc)
        _append_move(audit_id, "page_navigate_start", url=url)
        navigate_before = len(bucket)
        t_nav = time.monotonic()
        await tab.get(url)
        _append_move(audit_id, "page_navigate_ok", url=url)
        from core.audit.cdp_slice import runtime as cdp_runtime

        try:
            readiness = await cdp_runtime.wait_for_page_readiness(tab)
            _append_move(
                audit_id,
                "page_readiness",
                persist=False,
                url=url,
                ready=bool(readiness.get("ready")),
                elapsed_s=round(float(readiness.get("elapsed_s") or 0), 3),
                alloy=bool(readiness.get("alloy")),
                satellite=bool(readiness.get("satellite")),
                dataLayer=bool(readiness.get("dataLayer")),
            )
        except Exception as exc:
            logger.debug("page readiness skipped: %s", exc)
        page_blocked = False
        try:
            block = await _detect_block_from_tab(tab)
            if getattr(block, "blocked", False):
                page_blocked = True
                _append_move(
                    audit_id,
                    "page_blocked",
                    url=url,
                    reason=str(getattr(block, "reason", "") or "")[:300],
                    vendor=str(getattr(block, "vendor", "") or ""),
                )
        except Exception as exc:
            logger.debug("block detection skipped: %s", exc)
        try:
            consent_state = await cdp_runtime.apply_consent(tab)
            _append_move(
                audit_id,
                "consent_applied",
                url=url,
                cmp_detected=bool(consent_state.get("cmp_detected")),
                accepted=bool(consent_state.get("accepted")),
                vendor=str(consent_state.get("vendor") or ""),
            )
            if consent_state.get("accepted"):
                try:
                    await cdp_runtime.wait_for_page_readiness(tab, fallback_sleep_s=1.0)
                except Exception:
                    pass
                await _drain_js_beacons(tab, bucket)
                await _fill_missing_post_data(tab, bucket)
                if not _window_tracking_hits(platform, bucket, navigate_before):
                    try:
                        await tab.reload()
                        await cdp_runtime.wait_for_page_readiness(
                            tab, fallback_sleep_s=1.0
                        )
                        _append_move(
                            audit_id,
                            "consent_reload",
                            persist=False,
                            url=url,
                        )
                    except Exception:
                        pass
        except Exception as exc:
            logger.debug("apply_consent skipped: %s", exc)
        try:
            await _drain_js_beacons(tab, bucket)
            await _fill_missing_post_data(tab, bucket)
        except Exception:
            pass
        # Capture load-time Page View immediately — do not defer until late in scope.
        if "page_load" in specs:
            load_wait = _page_load_wait_s()
            page_load_hits = await _wait_for_tracking(
                platform,
                platform_id,
                bucket,
                navigate_before,
                prefer="page_view",
                wait_s=load_wait,
                miss_s=load_wait,
                tab=tab,
            )
            page_load_duration_s = time.monotonic() - t_nav
            _append_move(
                audit_id,
                "page_load_window_done",
                persist=False,
                url=url,
                hit_count=len(page_load_hits or []),
                duration_s=round(page_load_duration_s, 3),
                kinds=[
                    _classify_hit(platform_id, h) for h in (page_load_hits or [])[:5]
                ],
            )
        with get_db_session() as db:
            pending_commits = 0
            total_keys = len(ordered_keys)
            key_index = 0
            page_total = max(1, int(total_urls or 1))
            for key in ordered_keys:
                _check_run_audit_cancelled(
                    audit_id,
                    audit_session_id,
                    move="interaction_cancelled",
                )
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
                    _log_interaction_result(
                        audit_session_id,
                        url=url,
                        key=key,
                        action="skip",
                        label=key,
                        index=n + 1,
                        status="INFO",
                        hits=[],
                        note="no_spec",
                    )
                    key_index += 1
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
                prefer = _prefer_kind_for_key(key, str(getattr(spec, "action", "") or ""))
                t0 = time.monotonic()
                window_since = navigate_before if key == "page_load" else len(bucket)
                exercised = True
                skip_reason = ""
                hits: List[Dict[str, Any]] = []
                sibling_controls: List[Dict[str, Any]] = []
                probe_runs: List[Dict[str, Any]] = []
                try:
                    if page_blocked and key != "page_load":
                        exercised = False
                        skip_reason = "page_blocked"
                    elif key == "page_load":
                        await _drain_js_beacons(tab, bucket)
                        await _fill_missing_post_data(tab, bucket)
                        hits = _select_preferred_hits(
                            platform,
                            platform_id,
                            bucket,
                            navigate_before,
                            "page_view",
                        )
                        if not hits:
                            hits = page_load_hits or []
                    else:
                        if not _is_page_level_spec(spec):
                            skip_sibs = False
                            try:
                                from core.audit.cdp_slice.fast_probes import (
                                    skip_sibling_rows,
                                )

                                skip_sibs = bool(skip_sibling_rows())
                            except Exception:
                                skip_sibs = False
                            if not skip_sibs:
                                sibling_controls = await _snapshot_shared_tag_controls(
                                    tab, str(getattr(spec, "selector", "") or "")
                                )
                        for probe_control in _plan_shared_tag_probes(
                            spec, sibling_controls
                        ):
                            act_spec = spec
                            if isinstance(probe_control, dict):
                                act_spec = _spec_with_selector(
                                    spec,
                                    str(probe_control.get("selector") or ""),
                                )
                            run_since = len(bucket)
                            run_t0 = time.monotonic()
                            run_hits: List[Dict[str, Any]] = []
                            run_exercised = True
                            run_skip = ""
                            try:
                                act_result = await act(tab, act_spec)
                                run_exercised = bool(act_result.get("exercised"))
                                run_skip = str(act_result.get("reason") or "")
                                await _drain_js_beacons(tab, bucket)
                                await _fill_missing_post_data(tab, bucket)
                                if run_exercised:
                                    run_hits = await _wait_for_tracking(
                                        platform,
                                        platform_id,
                                        bucket,
                                        run_since,
                                        prefer=prefer,
                                        tab=tab,
                                    )
                                await _drain_js_beacons(tab, bucket)
                                await _restore_url(tab, url)
                            except Exception as probe_exc:
                                logger.warning(
                                    "interaction probe failed key=%s url=%s err=%s",
                                    key,
                                    url,
                                    probe_exc,
                                )
                                run_exercised = False
                                run_skip = str(probe_exc)[:200]
                            probe_runs.append(
                                {
                                    "probe_control": probe_control
                                    if isinstance(probe_control, dict)
                                    else None,
                                    "hits": run_hits,
                                    "exercised": run_exercised,
                                    "skip_reason": run_skip,
                                    "window_since": run_since,
                                    "duration_s": time.monotonic() - run_t0,
                                    "act_spec": act_spec,
                                }
                            )
                except Exception as exc:
                    logger.warning(
                        "interaction loop failed key=%s url=%s err=%s",
                        key,
                        url,
                        exc,
                    )
                    _append_move(
                        audit_id,
                        "interaction_error",
                        url=url,
                        key=key,
                        error=str(exc)[:300],
                    )
                runs_to_emit = probe_runs or [
                    {
                        "probe_control": None,
                        "hits": hits,
                        "exercised": exercised,
                        "skip_reason": skip_reason,
                        "window_since": window_since,
                        "duration_s": (
                            page_load_duration_s
                            if key == "page_load"
                            else time.monotonic() - t0
                        ),
                        "act_spec": spec,
                    }
                ]
                last_status = "INFO"
                probed_families = set()
                from core.audit.shared_tag import (
                    inherited_info_details,
                    inherited_metadata,
                    inherited_pass_details,
                    share_family,
                    siblings_in_family,
                    unprobed_details,
                )

                for run in runs_to_emit:
                    run_hits = list(run.get("hits") or [])
                    run_exercised = bool(run.get("exercised"))
                    run_skip = str(run.get("skip_reason") or "")
                    run_since = int(run.get("window_since") or window_since)
                    duration_s = float(run.get("duration_s") or 0.0)
                    probe_control = (
                        run.get("probe_control")
                        if isinstance(run.get("probe_control"), dict)
                        else None
                    )
                    act_spec = run.get("act_spec") or spec
                    window_hits = _window_tracking_hits(platform, bucket, run_since)
                    window_log = _format_window_hits(platform_id, window_hits)
                    evidence_urls = _hit_urls(run_hits)
                    kinds = [_classify_hit(platform_id, h) for h in run_hits[:5]]
                    n += 1
                    status = _scenario_status(exercised=run_exercised, hits=run_hits)
                    last_status = status
                    if status == "PASS":
                        passed += 1
                    scenario_id = f"scenario_{scenario_offset + n}"
                    probe_label = str(
                        (probe_control or {}).get("text") or spec.label or key
                    )
                    base_meta = (
                        _cdp_control_metadata(probe_control)
                        if isinstance(probe_control, dict)
                        else {"page_url": url, "control_label": probe_label}
                    )
                    element_metadata = _finalize_cdp_element_metadata(
                        {
                            **base_meta,
                            "selector": getattr(act_spec, "selector", None)
                            or base_meta.get("selector"),
                            "control_label": probe_label,
                            "prefer_kind": prefer,
                            "observed_kinds": kinds,
                            "exercised": run_exercised,
                            "skip_reason": run_skip,
                            "window_hits": window_log,
                        },
                        filter_key=key,
                        action=str(getattr(spec, "action", "") or ""),
                    )
                    db.add(
                        AnalyticsPresenceScenarioDB(
                            audit_id=audit_id,
                            scenario_id=scenario_id,
                            scenario_title=spec.label
                            if probe_control is None
                            else f"{spec.label} - {probe_label}",
                            status=status,
                            source_url=url,
                            interaction_filter_key=key,
                            evidence=evidence_urls[:3],
                            element_metadata=element_metadata,
                        )
                    )
                    page_scenarios.append(
                        {
                            "scenario_id": scenario_id,
                            "scenario_title": spec.label
                            if probe_control is None
                            else f"{spec.label} - {probe_label}",
                            "status": status,
                            "interaction_filter_key": key,
                            "source_url": url,
                            "evidence": evidence_urls[:5],
                            "window_since": run_since,
                            "prefer_kind": prefer,
                            "hit_ids": [_hit_id(h) for h in run_hits],
                            "element_metadata": element_metadata,
                        }
                    )
                    _log_interaction_result(
                        audit_session_id,
                        url=url,
                        key=key,
                        action=str(getattr(spec, "action", "") or "observe"),
                        label=probe_label,
                        index=n,
                        status=status,
                        hits=evidence_urls,
                        selector=str(getattr(act_spec, "selector", "") or "") or None,
                        duration_s=duration_s,
                        note=(
                            f"prefer={prefer}; kinds={','.join(kinds) or 'none'}"
                            + (f"; {run_skip}" if run_skip else "")
                        ),
                        window=window_log,
                    )
                    if probe_control and sibling_controls:
                        skip_sibs = False
                        try:
                            from core.audit.cdp_slice.fast_probes import (
                                skip_inherited_sibling_rows,
                                skip_sibling_rows,
                            )

                            skip_sibs = bool(
                                skip_inherited_sibling_rows() or skip_sibling_rows()
                            )
                        except Exception:
                            skip_sibs = False
                        family = share_family(probe_control)
                        probed_families.add(family)
                        if not skip_sibs:
                            sibs = siblings_in_family(
                                sibling_controls,
                                family=family,
                                probed_selector=str(
                                    probe_control.get("selector") or ""
                                ),
                            )
                            inherit_status = "PASS" if status == "PASS" else "INFO"
                            for sib in sibs:
                                n += 1
                                if inherit_status == "PASS":
                                    passed += 1
                                    sib_details = inherited_pass_details(
                                        key_label=str(spec.label or key),
                                        probed_label=probe_label,
                                        family=family,
                                        count=len(sibs) + 1,
                                    )
                                else:
                                    sib_details = inherited_info_details(
                                        probed_label=probe_label,
                                        family=family,
                                        probe_status=status,
                                    )
                                sib_id = f"scenario_{scenario_offset + n}"
                                sib_label = str(sib.get("text") or spec.label)
                                sib_meta = inherited_metadata(
                                    {
                                        "selector": sib.get("selector"),
                                        "control_label": sib_label,
                                        "tag": sib.get("tag"),
                                        "class_name": sib.get("class_name"),
                                        "prefer_kind": prefer,
                                    },
                                    family=family,
                                    probed_label=probe_label,
                                    sibling_labels=[
                                        str(item.get("text") or "") for item in sibs
                                    ],
                                    sibling_count=len(sibs) + 1,
                                )
                                db.add(
                                    AnalyticsPresenceScenarioDB(
                                        audit_id=audit_id,
                                        scenario_id=sib_id,
                                        scenario_title=f"{spec.label} - {sib_label}",
                                        status=inherit_status,
                                        source_url=url,
                                        interaction_filter_key=key,
                                        evidence=evidence_urls[:3]
                                        if inherit_status == "PASS"
                                        else [],
                                        details=sib_details,
                                        element_metadata=sib_meta,
                                    )
                                )
                                page_scenarios.append(
                                    {
                                        "scenario_id": sib_id,
                                        "scenario_title": f"{spec.label} - {sib_label}",
                                        "status": inherit_status,
                                        "interaction_filter_key": key,
                                        "source_url": url,
                                        "evidence": evidence_urls[:5]
                                        if inherit_status == "PASS"
                                        else [],
                                        "window_since": run_since,
                                        "prefer_kind": prefer,
                                        "hit_ids": [_hit_id(h) for h in run_hits]
                                        if inherit_status == "PASS"
                                        else [],
                                        "element_metadata": sib_meta,
                                    }
                                )
                if sibling_controls and probed_families:
                    seen_unprobed: set = set()
                    for ctrl in sibling_controls:
                        family = share_family(ctrl)
                        if family in probed_families:
                            continue
                        token = str(ctrl.get("selector") or ctrl.get("text") or "")
                        if not token or token in seen_unprobed:
                            continue
                        seen_unprobed.add(token)
                        n += 1
                        ctrl_label = str(ctrl.get("text") or spec.label)
                        sib_meta = inherited_metadata(
                            {
                                "selector": ctrl.get("selector"),
                                "control_label": ctrl_label,
                                "tag": ctrl.get("tag"),
                                "class_name": ctrl.get("class_name"),
                                "prefer_kind": prefer,
                            },
                            family=family,
                            probed_label="",
                            sibling_labels=[ctrl_label],
                            sibling_count=1,
                        )
                        sib_meta["shared_tag_inherited"] = False
                        sib_id = f"scenario_{scenario_offset + n}"
                        db.add(
                            AnalyticsPresenceScenarioDB(
                                audit_id=audit_id,
                                scenario_id=sib_id,
                                scenario_title=f"{spec.label} - {ctrl_label}",
                                status="INFO",
                                source_url=url,
                                interaction_filter_key=key,
                                evidence=[],
                                details=unprobed_details(family=family),
                                element_metadata=sib_meta,
                            )
                        )
                        page_scenarios.append(
                            {
                                "scenario_id": sib_id,
                                "scenario_title": f"{spec.label} - {ctrl_label}",
                                "status": "INFO",
                                "interaction_filter_key": key,
                                "source_url": url,
                                "evidence": [],
                                "prefer_kind": prefer,
                                "hit_ids": [],
                                "element_metadata": sib_meta,
                            }
                        )
                status = last_status
                pending_commits += 1
                if pending_commits >= commit_every or status == "PASS":
                    db.commit()
                    pending_commits = 0
                last_key = key == ordered_keys[-1] if ordered_keys else True
                should_persist = (
                    status == "PASS"
                    or n == 1
                    or n % progress_every == 0
                    or last_key
                )
                _append_move(
                    audit_id,
                    "interaction_done",
                    persist=should_persist,
                    url=url,
                    key=key,
                    status=status,
                    hit_count=len(evidence_urls),
                    prefer_kind=prefer,
                    observed_kinds=kinds,
                    total_n=scenario_offset + n,
                    passed=passed,
                )
                key_index += 1
                if should_persist:
                    page_completed = max(0, min(int(url_index or 1) - 1, page_total - 1))
                    _stamp_run_audit_page_progress(
                        audit_id=audit_id,
                        audit_session_id=audit_session_id,
                        total_urls=page_total,
                        completed_urls=page_completed,
                        current_url_index=int(url_index or 1),
                        current_page_total_interactions=total_keys,
                        current_page_completed_interactions=key_index,
                    )
            if pending_commits:
                db.commit()
        # Re-score FAILs whose window later received the preferred kind (not page_load-only).
        # One beacon is never assigned to two keys.
        try:
            await _drain_js_beacons(tab, bucket)
            await _fill_missing_post_data(tab, bucket)
        except Exception:
            pass
        used_ids = set()
        for row in page_scenarios:
            if str(row.get("status") or "").upper() == "PASS":
                used_ids.update(str(i) for i in (row.get("hit_ids") or []) if i)
        late_bound = 0
        for row in page_scenarios:
            status_u = str(row.get("status") or "").upper()
            if status_u != "FAIL":
                continue
            key = str(row.get("interaction_filter_key") or "")
            prefer = str(row.get("prefer_kind") or "click")
            since = int(row.get("window_since") or navigate_before)
            late_hits = [
                h
                for h in _select_preferred_hits(
                    platform, platform_id, bucket, since, prefer
                )
                if _hit_id(h) not in used_ids
            ]
            if not late_hits:
                continue
            evidence_urls = _hit_urls(late_hits)
            kinds = [_classify_hit(platform_id, h) for h in late_hits[:5]]
            row["status"] = "PASS"
            row["evidence"] = evidence_urls[:5]
            row["hit_ids"] = [_hit_id(h) for h in late_hits]
            meta = dict(row.get("element_metadata") or {})
            meta["observed_kinds"] = kinds
            meta["late_bind"] = True
            row["element_metadata"] = meta
            used_ids.update(_hit_id(h) for h in late_hits)
            passed += 1
            late_bound += 1
            try:
                with get_db_session() as db:
                    q = db.query(AnalyticsPresenceScenarioDB).filter(
                        AnalyticsPresenceScenarioDB.audit_id == audit_id,
                        AnalyticsPresenceScenarioDB.interaction_filter_key == key,
                        AnalyticsPresenceScenarioDB.source_url == url,
                    )
                    scen = q.order_by(AnalyticsPresenceScenarioDB.id.desc()).first()
                    if scen is not None:
                        scen.status = "PASS"
                        scen.evidence = evidence_urls[:3]
                        db.add(scen)
                        db.commit()
            except Exception as exc:
                logger.debug("late-bind db update skipped key=%s: %s", key, exc)
            _log_interaction_result(
                audit_session_id,
                url=url,
                key=key,
                action=str(meta.get("skip_reason") or prefer),
                label=str(row.get("scenario_title") or key),
                index=1,
                status="PASS",
                hits=evidence_urls,
                selector=str(meta.get("selector") or "") or None,
                duration_s=page_load_duration_s if key == "page_load" else None,
                note=f"late_bind prefer={prefer}; kinds={','.join(kinds) or 'none'}",
            )
            _append_move(
                audit_id,
                "interaction_late_bind",
                url=url,
                key=key,
                hit_count=len(evidence_urls),
                observed_kinds=kinds,
                passed=passed,
            )
        if late_bound:
            _append_move(
                audit_id,
                "late_bind_done",
                url=url,
                bound=late_bound,
                passed=passed,
            )
        try:
            from env_defaults import env_audit_page_load_reconcile

            if env_audit_page_load_reconcile():
                from core.audit.cdp_slice.page_load_reconcile import (
                    reconcile_page_load_scenarios,
                )

                before_status = {
                    id(row): str(row.get("status") or "").upper()
                    for row in page_scenarios
                }
                page_scenarios = reconcile_page_load_scenarios(
                    page_scenarios,
                    bucket=bucket,
                    platform=platform_id,
                )
                reconciled_n = 0
                for row in page_scenarios:
                    meta = row.get("element_metadata") if isinstance(row, dict) else None
                    if not isinstance(meta, dict) or not meta.get("page_load_reconciled"):
                        continue
                    if before_status.get(id(row)) == "PASS":
                        continue
                    if str(row.get("status") or "").upper() != "PASS":
                        continue
                    reconciled_n += 1
                    passed += 1
                    key = str(row.get("interaction_filter_key") or "page_load")
                    evidence_urls = [
                        str(item)
                        for item in (row.get("evidence") or [])
                        if str(item).strip()
                    ]
                    try:
                        with get_db_session() as db:
                            q = db.query(AnalyticsPresenceScenarioDB).filter(
                                AnalyticsPresenceScenarioDB.audit_id == audit_id,
                                AnalyticsPresenceScenarioDB.interaction_filter_key == key,
                                AnalyticsPresenceScenarioDB.source_url == url,
                            )
                            scen = q.order_by(
                                AnalyticsPresenceScenarioDB.id.desc()
                            ).first()
                            if scen is not None:
                                scen.status = "PASS"
                                scen.evidence = evidence_urls[:3]
                                scen.details = str(row.get("details") or scen.details)
                                extra_meta = dict(scen.element_metadata or {})
                                extra_meta.update(meta)
                                scen.element_metadata = extra_meta
                                db.add(scen)
                                db.commit()
                    except Exception as exc:
                        logger.debug(
                            "page_load reconcile db update skipped: %s", exc
                        )
                    _append_move(
                        audit_id,
                        "page_load_reconciled",
                        url=url,
                        key=key,
                        hit_count=len(evidence_urls),
                        passed=passed,
                    )
                if reconciled_n:
                    _append_move(
                        audit_id,
                        "page_load_reconcile_done",
                        url=url,
                        bound=reconciled_n,
                        passed=passed,
                    )
        except Exception as exc:
            logger.debug("page_load reconcile skipped: %s", exc)
        try:
            from env_defaults import env_audit_strict_interaction_kind

            if env_audit_strict_interaction_kind():
                from core.audit.cdp_slice.strict_kind_gate import (
                    apply_strict_interaction_kind,
                )

                before_status = {
                    id(row): str(row.get("status") or "").upper()
                    for row in page_scenarios
                }
                page_scenarios = apply_strict_interaction_kind(
                    page_scenarios,
                    bucket=bucket,
                    platform=platform_id,
                )
                gated_n = 0
                for row in page_scenarios:
                    meta = row.get("element_metadata") if isinstance(row, dict) else None
                    if not isinstance(meta, dict) or not meta.get("strict_kind_gated"):
                        continue
                    if before_status.get(id(row)) != "PASS":
                        continue
                    if str(row.get("status") or "").upper() != "FAIL":
                        continue
                    gated_n += 1
                    if passed > 0:
                        passed -= 1
                    key = str(row.get("interaction_filter_key") or "")
                    scenario_id = str(row.get("scenario_id") or "")
                    evidence_urls = [
                        str(item)
                        for item in (row.get("evidence") or [])
                        if str(item).strip()
                    ]
                    try:
                        with get_db_session() as db:
                            q = db.query(AnalyticsPresenceScenarioDB).filter(
                                AnalyticsPresenceScenarioDB.audit_id == audit_id,
                                AnalyticsPresenceScenarioDB.source_url == url,
                            )
                            if scenario_id:
                                q = q.filter(
                                    AnalyticsPresenceScenarioDB.scenario_id
                                    == scenario_id
                                )
                            elif key:
                                q = q.filter(
                                    AnalyticsPresenceScenarioDB.interaction_filter_key
                                    == key
                                )
                            scen = q.order_by(
                                AnalyticsPresenceScenarioDB.id.desc()
                            ).first()
                            if scen is not None:
                                scen.status = "FAIL"
                                scen.evidence = evidence_urls[:3]
                                scen.details = str(row.get("details") or scen.details)
                                extra_meta = dict(scen.element_metadata or {})
                                extra_meta.update(meta)
                                scen.element_metadata = extra_meta
                                db.add(scen)
                                db.commit()
                    except Exception as exc:
                        logger.debug(
                            "strict kind gate db update skipped key=%s: %s",
                            key,
                            exc,
                        )
                    _append_move(
                        audit_id,
                        "strict_kind_gated",
                        url=url,
                        key=key,
                        hit_count=len(evidence_urls),
                        passed=passed,
                    )
                if gated_n:
                    _append_move(
                        audit_id,
                        "strict_kind_gate_done",
                        url=url,
                        bound=gated_n,
                        passed=passed,
                    )
        except Exception as exc:
            logger.debug("strict kind gate skipped: %s", exc)
    finally:
        if browser is not None:
            from core.browser.nodriver_pool import teardown_chromium_browser

            _append_move(audit_id, "chromium_close_start", url=url, headless=headless)
            try:
                await teardown_chromium_browser(browser)
                _append_move(audit_id, "chromium_close_ok", url=url, headless=headless)
            except Exception as exc:
                logger.warning("chromium teardown failed url=%s: %s", url, exc)
                _append_move(
                    audit_id,
                    "chromium_close_failed",
                    url=url,
                    headless=headless,
                    error=str(exc)[:200],
                )
    _log_page_done(
        audit_session_id,
        url,
        scenarios=page_scenarios,
        attempted=n,
        passed=passed,
    )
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


def _count_run_audit_scenarios(audit_id: int) -> tuple[int, int]:
    with get_db_session() as db:
        try:
            total_n = (
                db.query(AnalyticsPresenceScenarioDB)
                .filter(AnalyticsPresenceScenarioDB.audit_id == audit_id)
                .count()
            )
            total_passed = (
                db.query(AnalyticsPresenceScenarioDB)
                .filter(
                    AnalyticsPresenceScenarioDB.audit_id == audit_id,
                    AnalyticsPresenceScenarioDB.status == "PASS",
                )
                .count()
            )
            return int(total_n), int(total_passed)
        except Exception:
            return 0, 0


def _finalize_run_audit_cancelled(
    audit_id: int,
    *,
    audit_session_id: Optional[str] = None,
) -> None:
    total_n, total_passed = _count_run_audit_scenarios(audit_id)
    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None:
            status_u = str(audit.overall_status or "").upper()
            if status_u not in {"CANCELLED", "COMPLETED", "PASS", "FAIL", "WARN", "WARNING"}:
                audit.overall_status = "CANCELLED"
            audit.total_scenarios = total_n
            audit.passed_scenarios = total_passed
            technical = dict(audit.technical_details or {})
            technical["run_audit_finished_at"] = _utc_now_iso()
            technical["run_audit_cancelled_cooperative"] = True
            audit.technical_details = technical
            from models.base import utc_now

            audit.last_progress_at = utc_now()
            db.add(audit)
        db.commit()
    _append_move(
        audit_id,
        "audit_finalize",
        total_n=total_n,
        passed=total_passed,
        overall_status="CANCELLED",
    )
    _end_crawl_logging(
        audit_session_id,
        overall_status="CANCELLED",
        total_scenarios=total_n,
        passed=total_passed,
        note="celery_audit_consumer_cancelled",
    )


def _finalize_run_audit_time_limit(
    audit_id: int,
    *,
    audit_session_id: Optional[str] = None,
    reason: str = "soft_time_limit_exceeded",
) -> None:
    total_n, total_passed = _count_run_audit_scenarios(audit_id)
    with get_db_session() as db:
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None and str(audit.overall_status or "").upper() in {
            "RUNNING",
            "PENDING",
            "",
        }:
            audit.overall_status = "FAILED"
            audit.total_scenarios = total_n
            audit.passed_scenarios = total_passed
            technical = dict(audit.technical_details or {})
            technical["run_audit_finished_at"] = _utc_now_iso()
            technical["run_audit_error"] = reason
            audit.technical_details = technical
            from models.base import utc_now

            audit.last_progress_at = utc_now()
            db.add(audit)
        db.commit()
    _append_move(
        audit_id,
        "audit_failed",
        error=reason,
        overall_status="FAILED",
        total_n=total_n,
        passed=total_passed,
    )
    _end_crawl_logging(
        audit_session_id,
        overall_status="FAILED",
        total_scenarios=total_n,
        passed=total_passed,
        error=reason,
        note="celery_audit_consumer_time_limit",
    )


def finalize_audit(
    audit_id,
    total_n,
    total_passed,
    *,
    audit_session_id: Optional[str] = None,
):
    info_n = 0
    with get_db_session() as db:
        try:
            info_n = (
                db.query(AnalyticsPresenceScenarioDB)
                .filter(
                    AnalyticsPresenceScenarioDB.audit_id == audit_id,
                    AnalyticsPresenceScenarioDB.status == "INFO",
                )
                .count()
            )
        except Exception:
            info_n = 0
        failed = max(0, int(total_n) - int(total_passed) - int(info_n))
        scored = int(total_passed) + failed
        if total_n <= 0:
            overall = "FAIL"
        elif scored == 0:
            overall = "WARN"
        elif failed == 0:
            overall = "PASS"
        elif total_passed == 0:
            overall = "FAIL"
        else:
            overall = "WARN"
        health = int(100 * total_passed / scored) if scored else 0
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if audit is not None:
            audit.overall_status = overall
            audit.total_scenarios = total_n
            audit.passed_scenarios = total_passed
            audit.failed_scenarios = failed
            audit.health_score = health
            technical = dict(audit.technical_details or {})
            technical["run_audit_finished_at"] = _utc_now_iso()
            technical["run_audit_pipeline"] = "celery_audit_consumer"
            technical["run_audit_info_scenarios"] = int(info_n)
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
    _end_crawl_logging(
        audit_session_id,
        overall_status=overall,
        health_score=health,
        total_scenarios=total_n,
        passed=total_passed,
        failed=failed,
        note="celery_audit_consumer",
    )


async def visit(
    url,
    audit_id,
    scope,
    audit_type,
    *,
    audit_session_id: Optional[str] = None,
    project_id: Optional[int] = None,
):
    platform_id = _resolve_audit_type(audit_type)
    _start_crawl_logging(
        audit_session_id=audit_session_id,
        audit_type=platform_id,
        project_id=project_id,
        initial_url=url,
        audit_id=audit_id,
    )
    try:
        _stamp_run_audit_page_progress(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            total_urls=1,
            completed_urls=0,
            discovered_urls=[url] if url else None,
        )
        n, passed, _ = await visit_page(
            url,
            audit_id,
            scope,
            platform_id,
            0,
            audit_session_id=audit_session_id,
            url_index=1,
            total_urls=1,
        )
        _stamp_run_audit_page_progress(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            total_urls=1,
            completed_urls=1,
        )
        finalize_audit(
            audit_id,
            n,
            passed,
            audit_session_id=audit_session_id,
        )
    except RunAuditCancelledError:
        _finalize_run_audit_cancelled(
            audit_id,
            audit_session_id=audit_session_id,
        )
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
        _end_crawl_logging(
            audit_session_id,
            overall_status="FAILED",
            error=str(exc)[:500],
            note="celery_audit_consumer",
        )


async def run_multi(audit_id, req, *, audit_session_id: Optional[str] = None):
    platform_id = _resolve_audit_type(
        req.get("audit_type") or (req.get("audit_types") or ["launch"])[0]
    )
    project_id = _project_id_from_req(req)
    try:
        _check_run_audit_cancelled(audit_id, audit_session_id, move="multi_url_cancelled")
        urls = await resolve_url_list(req)
        scope = _resolve_scope(req)
        _start_crawl_logging(
            audit_session_id=audit_session_id,
            audit_type=platform_id,
            project_id=project_id,
            initial_url=urls[0] if urls else req.get("url"),
            audit_id=audit_id,
        )
        _append_move(
            audit_id,
            "multi_url_start",
            url_count=len(urls),
            scope_count=len(scope),
            audit_type=platform_id,
            headless=_headless_enabled(),
            urls=urls[:20],
        )
        page_total = max(1, len(urls))
        _stamp_run_audit_page_progress(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            total_urls=page_total,
            completed_urls=0,
            discovered_urls=list(urls[:500]),
        )
        inflight = _page_parallel_cap()
        total_n = 0
        total_passed = 0
        if inflight > 1 and page_total > 1:
            from core.audit.cdp_slice.page_parallel import scenario_offset_for_page

            _append_move(
                audit_id,
                "multi_url_parallel",
                inflight=inflight,
                url_count=page_total,
            )
            sem = asyncio.Semaphore(inflight)
            counter_lock = asyncio.Lock()
            completed = 0

            async def _run_one(idx: int, page_url: str) -> None:
                nonlocal completed, total_n, total_passed
                _check_run_audit_cancelled(
                    audit_id,
                    audit_session_id,
                    move="parallel_page_cancelled",
                )
                async with sem:
                    await asyncio.sleep(0.2 * ((idx - 1) % inflight))
                    try:
                        n, passed, _ = await visit_page(
                            page_url,
                            audit_id,
                            scope,
                            platform_id,
                            scenario_offset_for_page(idx),
                            audit_session_id=audit_session_id,
                            url_index=idx,
                            total_urls=page_total,
                        )
                    except RunAuditCancelledError:
                        raise
                    except Exception as page_exc:
                        logger.exception(
                            "run_audit parallel page failed audit_id=%s url=%s",
                            audit_id,
                            page_url,
                        )
                        _append_move(
                            audit_id,
                            "page_visit_failed",
                            url=page_url,
                            error=str(page_exc)[:500],
                        )
                        n, passed = 0, 0
                    async with counter_lock:
                        completed += 1
                        total_n += n
                        total_passed += passed
                        done = completed
                    _stamp_run_audit_page_progress(
                        audit_id=audit_id,
                        audit_session_id=audit_session_id,
                        total_urls=page_total,
                        completed_urls=done,
                    )

            await asyncio.gather(
                *[_run_one(idx, url) for idx, url in enumerate(urls, start=1)]
            )
        else:
            scenario_offset = 0
            for idx, url in enumerate(urls, start=1):
                _check_run_audit_cancelled(
                    audit_id,
                    audit_session_id,
                    move="serial_page_cancelled",
                )
                n, passed, scenario_offset = await visit_page(
                    url,
                    audit_id,
                    scope,
                    platform_id,
                    scenario_offset,
                    audit_session_id=audit_session_id,
                    url_index=idx,
                    total_urls=page_total,
                )
                total_n += n
                total_passed += passed
                _stamp_run_audit_page_progress(
                    audit_id=audit_id,
                    audit_session_id=audit_session_id,
                    total_urls=page_total,
                    completed_urls=idx,
                )
        finalize_audit(
            audit_id,
            total_n,
            total_passed,
            audit_session_id=audit_session_id,
        )
    except RunAuditCancelledError:
        _finalize_run_audit_cancelled(
            audit_id,
            audit_session_id=audit_session_id,
        )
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
        _end_crawl_logging(
            audit_session_id,
            overall_status="FAILED",
            error=str(exc)[:500],
            note="celery_audit_consumer",
        )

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
    audit_type = _resolve_audit_type(
        req.get("audit_type") or (req.get("audit_types") or ["launch"])[0]
    )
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
    try:
        _run_async(
            visit(
                req["url"],
                audit_id,
                scope,
                audit_type,
                audit_session_id=session_id,
                project_id=_project_id_from_req(req),
            )
        )
    except RunAuditCancelledError:
        _finalize_run_audit_cancelled(audit_id, audit_session_id=session_id)
    except SoftTimeLimitExceeded:
        logger.warning(
            "run_audit handle soft time limit audit_id=%s session=%s",
            audit_id,
            session_id,
        )
        _finalize_run_audit_time_limit(audit_id, audit_session_id=session_id)
    finally:
        _stamp_run_audit_teardown_status(audit_id, audit_session_id=session_id)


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
    try:
        _run_async(run_multi(audit_id, req, audit_session_id=session_id))
    except RunAuditCancelledError:
        _finalize_run_audit_cancelled(audit_id, audit_session_id=session_id)
    except SoftTimeLimitExceeded:
        logger.warning(
            "run_audit handle_multiple_urls soft time limit audit_id=%s session=%s",
            audit_id,
            session_id,
        )
        _finalize_run_audit_time_limit(audit_id, audit_session_id=session_id)
    finally:
        _stamp_run_audit_teardown_status(audit_id, audit_session_id=session_id)
