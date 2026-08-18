"""Pure ops-dashboard projection: KPIs + a unified job queue.

Input rows come from ``db.query.ops_dashboard_queries``. This module does not
touch the database so banding, copy, and KPI math stay unit-testable.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE, SCAN_TYPE_TAG

SLA_HOURS = 24
HEALTHY_SCORE_MIN = 80
UNUSED_LOOKBACK_DAYS = 30

SCAN_OK_STATUSES = {
    "PASS",
    "WARN",
    "FAIL",
    "COMPLETED",
    "UNKNOWN",
    "GOOD",
    "EXCELLENT",
    "FAIR",
    "POOR",
    "CRITICAL",
}
SCAN_FAIL_STATUSES = {"FAILED", "CANCELLED", "CANCELED", "STOPPED", "ERROR"}
SCAN_RUNNING_STATUSES = {"RUNNING", "IN_PROGRESS"}
SCHEDULE_FAIL_STATUSES = {"error", "failed"}
SCHEDULE_RUNNING_STATUSES = {"running", "triggered", "manual_triggered", "triggering"}

SCAN_TYPE_LABELS = {
    SCAN_TYPE_DEEP: "Deep Scan",
    SCAN_TYPE_PAGE: "Page Scan",
    SCAN_TYPE_TAG: "Tag Scan",
}

_STATUS_BUCKET = {
    "PASS": "accurate",
    "WARN": "mistracked",
    "FAIL": "untracked",
    "ORPHAN": "unused",
}

PLATFORM_CARDS = (
    ("gtm", "Google Tag Manager"),
    ("adobe_launch", "Adobe Launch"),
    ("adobe_experience_platform", "Adobe Experience Platform"),
)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _as_dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _upper(value: Any) -> str:
    return str(value or "").strip().upper()


def _lower(value: Any) -> str:
    return str(value or "").strip().lower()


def site_name(site: Dict[str, Any]) -> str:
    return (
        str(site.get("name") or "").strip()
        or str(site.get("title") or "").strip()
        or f"Site {site.get('id')}"
    )


def scan_type_label(raw: Any) -> str:
    key = _lower(raw)
    return SCAN_TYPE_LABELS.get(key, "Scan")


def _audit_scan_type(audit: Dict[str, Any]) -> str:
    details = _as_dict(audit.get("technical_details"))
    evidence = _as_dict(audit.get("evidence_summary"))
    return str(
        details.get("scan_type")
        or evidence.get("scan_type")
        or details.get("audit_depth")
        or ""
    )


def _audit_progress(audit: Dict[str, Any]) -> Optional[int]:
    details = _as_dict(audit.get("technical_details"))
    evidence = _as_dict(audit.get("evidence_summary"))
    metrics = _as_dict(audit.get("performance_metrics"))
    raw = (
        details.get("progress_percentage")
        or evidence.get("progress_percentage")
        or metrics.get("progress_percentage")
    )
    try:
        if raw is None:
            return None
        return max(0, min(100, int(raw)))
    except (TypeError, ValueError):
        return None


def _audit_page_counts(audit: Dict[str, Any]) -> Tuple[Optional[int], Optional[int]]:
    details = _as_dict(audit.get("technical_details"))
    evidence = _as_dict(audit.get("evidence_summary"))
    done = (
        evidence.get("total_pages_scanned")
        or details.get("pages_completed")
        or details.get("pages_done")
    )
    total = (
        details.get("max_pages")
        or details.get("page_limit")
        or evidence.get("total_pages")
        or details.get("pages_total")
    )
    try:
        done_n = int(done) if done is not None else None
    except (TypeError, ValueError):
        done_n = None
    try:
        total_n = int(total) if total is not None else None
    except (TypeError, ValueError):
        total_n = None
    return done_n, total_n


def _audit_error(audit: Dict[str, Any]) -> str:
    details = _as_dict(audit.get("technical_details"))
    evidence = _as_dict(audit.get("evidence_summary"))
    for key in ("error", "stop_reason", "failure_reason", "message"):
        text = str(details.get(key) or evidence.get(key) or "").strip()
        if text:
            return text[:160]
    return ""


def _audit_elapsed_seconds(audit: Dict[str, Any]) -> Optional[float]:
    metrics = _as_dict(audit.get("performance_metrics"))
    details = _as_dict(audit.get("technical_details"))
    evidence = _as_dict(audit.get("evidence_summary"))
    for blob, key, scale in (
        (metrics, "elapsed_ms", 0.001),
        (details, "elapsed_ms", 0.001),
        (evidence, "elapsed_ms", 0.001),
        (metrics, "elapsed_s", 1.0),
        (details, "elapsed_s", 1.0),
        (evidence, "elapsed_s", 1.0),
    ):
        raw = blob.get(key)
        try:
            if raw is None:
                continue
            value = float(raw) * scale
            if value > 0:
                return value
        except (TypeError, ValueError):
            continue
    scanning = str(evidence.get("scanning_time") or details.get("scanning_time") or "")
    return _parse_scanning_time(scanning)


def _parse_scanning_time(label: str) -> Optional[float]:
    text = str(label or "").strip().lower()
    if not text:
        return None
    minutes = 0.0
    seconds = 0.0
    parts = text.replace(",", " ").split()
    i = 0
    while i < len(parts):
        token = parts[i]
        if token.endswith("m") and token[:-1].isdigit():
            minutes = float(token[:-1])
        elif token.endswith("s") and token[:-1].replace(".", "", 1).isdigit():
            seconds = float(token[:-1])
        elif token.isdigit() and i + 1 < len(parts):
            unit = parts[i + 1]
            if unit.startswith("m"):
                minutes = float(token)
                i += 1
            elif unit.startswith("s"):
                seconds = float(token)
                i += 1
        i += 1
    total = minutes * 60 + seconds
    return total if total > 0 else None


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None or seconds <= 0:
        return "—"
    whole = int(round(seconds))
    minutes, secs = divmod(whole, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def format_age(value: Optional[datetime], now: datetime) -> str:
    moment = _as_utc(value)
    current = _as_utc(now) or datetime.now(timezone.utc)
    if moment is None:
        return "just now"
    delta = current - moment
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 48:
        return f"{hours}h ago"
    return moment.strftime("%d %b")


def format_hours_short(value: Optional[datetime], now: datetime) -> str:
    moment = _as_utc(value)
    current = _as_utc(now) or datetime.now(timezone.utc)
    if moment is None:
        return "0m"
    seconds = max(0, int((current - moment).total_seconds()))
    minutes = seconds // 60
    if minutes < 60:
        return f"{max(1, minutes)}m" if seconds >= 60 else "0m"
    return f"{minutes // 60}h"


def _platform_label(raw: Any) -> str:
    key = _lower(raw)
    if key in {"gtm", "google_tag_manager"}:
        return "GTM"
    if key in {"aep", "aep_websdk", "websdk", "adobe_experience_platform"}:
        return "AEP Web SDK"
    if key in {"adobe", "launch", "adobe_launch"}:
        return "Launch"
    return str(raw or "scan").strip() or "scan"


def _detected_tools_line(site: Dict[str, Any]) -> str:
    raw = str(site.get("detected_tools") or site.get("analytics_tool") or "").strip()
    if not raw:
        return "no analytics tools recorded"
    return f"{raw} detected"


def _job(
    *,
    job_id: str,
    band: str,
    group: str,
    tone: str,
    status: str,
    title: str,
    meta: str,
    action: str,
    action_href: str,
    created_at: Optional[datetime],
    secondary: Optional[str] = None,
    secondary_href: Optional[str] = None,
    progress: Optional[int] = None,
    blocking: bool = False,
    requester: str = "",
) -> Dict[str, Any]:
    return {
        "id": job_id,
        "band": band,
        "group": group,
        "tone": tone,
        "status": status,
        "title": title,
        "meta": meta,
        "progress": progress,
        "action": action,
        "action_href": action_href,
        "secondary": secondary,
        "secondary_href": secondary_href,
        "created_at": created_at.isoformat() if created_at else None,
        "blocking": blocking,
        "requester": requester,
    }


def _inspect_href(project_id: Optional[int] = None) -> str:
    if project_id:
        return f"/?projectId={int(project_id)}"
    return "/"


def _findings_href(project_id: int, session_id: str = "") -> str:
    if session_id:
        return f"/audit?projectId={int(project_id)}&auditSessionId={session_id}"
    return f"/audit?projectId={int(project_id)}"


def _progress_href(project_id: int, session_id: str) -> str:
    return _findings_href(project_id, session_id)


def _bucket_scenarios(
    rows: Sequence[Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    by_project: Dict[int, Dict[str, Any]] = defaultdict(
        lambda: {
            "accurate": 0,
            "untracked": 0,
            "mistracked": 0,
            "unused": 0,
            "untracked_names": [],
            "mistracked_names": [],
            "unused_names": [],
        }
    )
    for row in rows:
        try:
            project_id = int(row.get("project_id") or 0)
        except (TypeError, ValueError):
            continue
        if project_id <= 0:
            continue
        bucket = _STATUS_BUCKET.get(_upper(row.get("status")))
        if not bucket:
            continue
        acc = by_project[project_id]
        acc[bucket] += 1
        if bucket == "accurate":
            continue
        name = str(row.get("title") or row.get("filter_key") or "").strip()
        name_key = f"{bucket}_names"
        if name and name not in acc[name_key] and len(acc[name_key]) < 3:
            acc[name_key].append(name)
    return by_project


def _interaction_totals(by_project: Dict[int, Dict[str, Any]]) -> Dict[str, int]:
    totals = {"accurate": 0, "untracked": 0, "mistracked": 0, "unused": 0}
    for acc in by_project.values():
        for key in totals:
            totals[key] += int(acc.get(key) or 0)
    totals["required"] = sum(totals.values())
    return totals


def _percent(numerator: int, denominator: int) -> int:
    if denominator <= 0:
        return 0
    return int(round(100.0 * numerator / denominator))


def _sites_index(sites: Sequence[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    out: Dict[int, Dict[str, Any]] = {}
    for site in sites:
        try:
            out[int(site["id"])] = site
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _latest_by_project(audits: Sequence[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    latest: Dict[int, Dict[str, Any]] = {}
    for audit in audits:
        try:
            project_id = int(audit.get("project_id") or 0)
        except (TypeError, ValueError):
            continue
        if project_id <= 0:
            continue
        current = latest.get(project_id)
        if current is None:
            latest[project_id] = audit
            continue
        left = _as_utc(audit.get("created_date")) or datetime.min.replace(tzinfo=timezone.utc)
        right = _as_utc(current.get("created_date")) or datetime.min.replace(tzinfo=timezone.utc)
        if left > right or (
            left == right and int(audit.get("id") or 0) > int(current.get("id") or 0)
        ):
            latest[project_id] = audit
    return latest


def _tracking_ratio(audits: Iterable[Dict[str, Any]]) -> Tuple[int, int]:
    proven = 0
    required = 0
    for audit in audits:
        required += max(0, int(audit.get("total_scenarios") or 0))
        proven += max(0, int(audit.get("passed_scenarios") or 0))
    return proven, required


def _build_scan_jobs(
    *,
    sites: Dict[int, Dict[str, Any]],
    latest: Dict[int, Dict[str, Any]],
    running: Sequence[Dict[str, Any]],
    now: datetime,
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    running_projects = set()
    for audit in running:
        project_id = int(audit.get("project_id") or 0)
        site = sites.get(project_id) or {}
        name = site_name(site) if site else f"project {project_id}"
        kind = scan_type_label(_audit_scan_type(audit))
        platform = _platform_label(
            _as_dict(audit.get("technical_details")).get("audit_type")
            or _as_dict(audit.get("technical_details")).get("platform")
            or site.get("analytics_tool")
        )
        done, total = _audit_page_counts(audit)
        progress = _audit_progress(audit)
        if progress is None and done is not None and total:
            progress = _percent(done, total)
        page_bit = f"{done} of {total} pages" if done is not None and total else "in progress"
        findings = int(audit.get("failed_scenarios") or 0) + int(audit.get("warning_scenarios") or 0)
        findings_bit = f" · {findings} findings so far" if findings else ""
        started = format_age(_as_utc(audit.get("created_date")), now)
        session_id = str(audit.get("session_id") or "")
        jobs.append(
            _job(
                job_id=f"running:{audit.get('id')}",
                band="watch",
                group="running",
                tone="info",
                status="Running",
                title=f"{kind} running on {name}",
                meta=f"{platform} · {page_bit} · started {started}{findings_bit}",
                action="Open progress" if kind != "Page Scan" else "Open live findings",
                action_href=_progress_href(project_id, session_id),
                created_at=_as_utc(audit.get("created_date")),
                progress=progress,
            )
        )
        running_projects.add(project_id)

    for project_id, audit in latest.items():
        if project_id in running_projects:
            continue
        status = _upper(audit.get("overall_status"))
        if status not in SCAN_FAIL_STATUSES:
            continue
        site = sites.get(project_id) or {}
        name = site_name(site)
        kind = scan_type_label(_audit_scan_type(audit))
        done, total = _audit_page_counts(audit)
        reason = _audit_error(audit) or ("Cancelled" if "CANCEL" in status else "Stopped")
        page_bit = f"Stopped at {done}/{total} pages" if done is not None and total else reason
        if done is not None and total and reason:
            page_bit = f"{page_bit} · {reason}"
        label = "Failed" if status == "FAILED" or status == "ERROR" else "Stopped"
        jobs.append(
            _job(
                job_id=f"failed:{audit.get('id')}",
                band="now",
                group="failed",
                tone="error",
                status=label,
                title=f"{kind} {'failed' if label == 'Failed' else 'stopped'} on {name}",
                meta=f"{page_bit} · {format_age(_as_utc(audit.get('created_date')), now)}",
                action="Retry inspect",
                action_href=_inspect_href(project_id),
                created_at=_as_utc(audit.get("created_date")),
                secondary="Fix URL",
                secondary_href=_inspect_href(project_id),
                blocking=True,
            )
        )
    return jobs


def _build_gap_jobs(
    *,
    sites: Dict[int, Dict[str, Any]],
    latest: Dict[int, Dict[str, Any]],
    buckets: Dict[int, Dict[str, Any]],
    now: datetime,
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for project_id, acc in buckets.items():
        site = sites.get(project_id) or {}
        name = site_name(site)
        audit = latest.get(project_id) or {}
        scan_day = ""
        created = _as_utc(audit.get("created_date"))
        if created:
            scan_day = created.strftime("%d %b")
        session_id = str(audit.get("session_id") or "")
        kind = scan_type_label(_audit_scan_type(audit)) if audit else "Deep Scan"
        untracked = int(acc.get("untracked") or 0)
        mistracked = int(acc.get("mistracked") or 0)
        unused = int(acc.get("unused") or 0)
        if untracked:
            names = ", ".join(acc.get("untracked_names") or []) or "key interactions"
            jobs.append(
                _job(
                    job_id=f"untracked:{project_id}",
                    band="watch",
                    group="gaps",
                    tone="warn",
                    status="Untracked",
                    title=f"{untracked} T1 interactions untracked on {name}",
                    meta=f"{names} · {kind}, {scan_day}".strip(" ·"),
                    action="Open findings",
                    action_href=_findings_href(project_id, session_id),
                    created_at=created,
                )
            )
        if mistracked:
            names = ", ".join(acc.get("mistracked_names") or []) or "payload mismatch"
            jobs.append(
                _job(
                    job_id=f"mistracked:{project_id}",
                    band="watch",
                    group="gaps",
                    tone="warn",
                    status="Mistracked",
                    title=f"{mistracked} T1 interactions mistracked on {name}",
                    meta=f"{names} · {kind}, {scan_day}".strip(" ·"),
                    action="Open findings",
                    action_href=_findings_href(project_id, session_id),
                    created_at=created,
                )
            )
        if unused:
            names = ", ".join(acc.get("unused_names") or []) or "tracked interactions"
            jobs.append(
                _job(
                    job_id=f"unused:{project_id}",
                    band="later",
                    group="gaps",
                    tone="neutral",
                    status="Unused",
                    title=f"{unused} tracked interactions unused on {name}",
                    meta=(
                        f"{names} · no beacons in {UNUSED_LOOKBACK_DAYS} days · "
                        "candidates for removal from the XDR contract"
                    ),
                    action="Open findings",
                    action_href=_findings_href(project_id, session_id),
                    created_at=created,
                )
            )
    return jobs


def _build_never_inspected_jobs(
    sites: Sequence[Dict[str, Any]],
    latest: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for site in sites:
        project_id = int(site.get("id") or 0)
        if project_id in latest:
            continue
        created = _as_utc(site.get("created_at"))
        added = created.strftime("%d %b") if created else "recently"
        jobs.append(
            _job(
                job_id=f"never:{project_id}",
                band="later",
                group="never",
                tone="neutral",
                status="Never inspected",
                title=f"{site_name(site)} has never been inspected",
                meta=f"Added {added} · {_detected_tools_line(site)} · no baseline",
                action="Start inspect",
                action_href=_inspect_href(project_id),
                created_at=created,
            )
        )
    return jobs


def _build_schedule_jobs(
    *,
    sites: Dict[int, Dict[str, Any]],
    schedules: Sequence[Dict[str, Any]],
    now: datetime,
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    current = _as_utc(now) or datetime.now(timezone.utc)
    for schedule in schedules:
        if not schedule.get("is_active"):
            continue
        project_id = int(schedule.get("project_id") or 0)
        site = sites.get(project_id) or {}
        name = site_name(site) if site else f"project {project_id}"
        kind = scan_type_label(schedule.get("scan_type") or schedule.get("audit_depth"))
        last_status = _lower(schedule.get("last_status"))
        next_run = _as_utc(schedule.get("next_run_at"))
        last_run = _as_utc(schedule.get("last_run_at"))
        if last_status in SCHEDULE_FAIL_STATUSES:
            when = (last_run or next_run or current).strftime("%d %b %H:%M")
            jobs.append(
                _job(
                    job_id=f"sched-fail:{schedule.get('id')}",
                    band="watch",
                    group="schedules",
                    tone="warn",
                    status="Failed run",
                    title=f"{_cadence_label(schedule)} {kind} failed on {name}",
                    meta=f"{when} · last status {last_status}",
                    action="Open Schedule",
                    action_href="/schedule",
                    created_at=last_run or next_run,
                )
            )
            continue
        if last_status in SCHEDULE_RUNNING_STATUSES:
            continue
        if next_run and next_run < current:
            missed = 1
            interval = schedule.get("interval_days")
            try:
                interval_n = int(interval) if interval else 0
            except (TypeError, ValueError):
                interval_n = 0
            if interval_n > 0:
                missed = max(1, int((current - next_run).total_seconds() // (interval_n * 86400)) + 1)
            due = next_run.strftime("%d %b %H:%M")
            jobs.append(
                _job(
                    job_id=f"sched-overdue:{schedule.get('id')}",
                    band="watch",
                    group="schedules",
                    tone="warn",
                    status="Overdue",
                    title=f"{_cadence_label(schedule)} {kind} overdue on {name}",
                    meta=f"Due {due} · {missed} run{'s' if missed != 1 else ''} missed",
                    action="Open Schedule",
                    action_href="/schedule",
                    created_at=next_run,
                )
            )
    return jobs


def _cadence_label(schedule: Dict[str, Any]) -> str:
    if _lower(schedule.get("schedule_type")) == "interval_days":
        try:
            days = int(schedule.get("interval_days") or 0)
        except (TypeError, ValueError):
            days = 0
        if days == 1:
            return "Nightly"
        if days == 7:
            return "Weekly"
        if days > 0:
            return f"Every {days} days"
    return "Scheduled"


def _build_approval_jobs(
    *,
    sites: Dict[int, Dict[str, Any]],
    requests: Sequence[Dict[str, Any]],
    now: datetime,
) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for row in requests:
        if _lower(row.get("status")) != "pending":
            continue
        project_id = int(row.get("project_id") or 0)
        site = sites.get(project_id) or {}
        name = str(row.get("project_title") or "").strip() or site_name(site)
        action = _lower(row.get("action")) or "heal"
        kind = "Heal request" if action != "rollback" else "Rollback request"
        platform = _platform_label(row.get("deployment_type"))
        summary = _as_dict(row.get("payload_summary") or row.get("payload"))
        row_count = int(summary.get("row_count") or len(summary.get("row_keys") or []) or 0)
        categories = summary.get("categories") or []
        scope = (
            f"{row_count} {platform} rows"
            if row_count
            else f"{len(categories)} categories"
            if categories
            else f"{platform} change"
        )
        requester = _requester_name(row)
        created = _as_utc(row.get("created_at"))
        waited = format_hours_short(created, now)
        jobs.append(
            _job(
                job_id=f"approval:{row.get('id')}",
                band="now",
                group="approvals",
                tone="warn",
                status="Awaiting approval",
                title=f"{kind} — {name}",
                meta=f"{scope} · {requester} · waiting {waited} of {SLA_HOURS}h SLA",
                action="Go to Approvals",
                action_href="/approvals",
                created_at=created,
                blocking=True,
                requester=requester,
            )
        )
    return jobs


def _requester_name(row: Dict[str, Any]) -> str:
    email = str(row.get("requested_by_email") or "").strip()
    if email and "@" in email:
        return email.split("@", 1)[0]
    if email:
        return email
    return str(row.get("requested_by_role") or "teammate")


def _build_platform_cards(connections: Dict[str, Any]) -> List[Dict[str, Any]]:
    platforms = _as_dict(connections.get("platforms"))
    cards: List[Dict[str, Any]] = []
    for key, short in PLATFORM_CARDS:
        row = _as_dict(platforms.get(key))
        status = _lower(row.get("status"))
        connected = bool(row.get("connected")) or status == "connected"
        synced = _as_utc(row.get("last_synced_at"))
        if connected:
            state = "Connected"
            if synced:
                state = f"Connected · synced {synced.strftime('%H:%M')}"
            tone = "ok"
            action = "Manage"
        elif status in {"pending", "error", "expired"}:
            state = "Needs reconnect · key expired"
            tone = "bad"
            action = "Reconnect"
        else:
            state = "Not connected"
            tone = "bad"
            action = "Connect"
        cards.append(
            {
                "key": key,
                "short": short,
                "state": state,
                "tone": tone,
                "action": action,
                "href": "/configuration/integrations",
            }
        )
    return cards


def _scan_success_series(
    window_audits: Sequence[Dict[str, Any]],
    *,
    now: datetime,
    window_days: int,
) -> Dict[str, Any]:
    current = _as_utc(now) or datetime.now(timezone.utc)
    start = (current - timedelta(days=window_days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    by_day: Dict[str, Dict[str, int]] = {}
    for offset in range(window_days):
        day = (start + timedelta(days=offset)).date().isoformat()
        by_day[day] = {"ok": 0, "fail": 0}
    durations: List[float] = []
    for audit in window_audits:
        created = _as_utc(audit.get("created_date"))
        if created is None:
            continue
        day = created.date().isoformat()
        if day not in by_day:
            continue
        status = _upper(audit.get("overall_status"))
        if status in SCAN_RUNNING_STATUSES:
            continue
        if status in SCAN_FAIL_STATUSES:
            by_day[day]["fail"] += 1
        else:
            by_day[day]["ok"] += 1
            elapsed = _audit_elapsed_seconds(audit)
            if elapsed:
                durations.append(elapsed)
    days = [by_day[key] for key in sorted(by_day)]
    total_ok = sum(item["ok"] for item in days)
    total_fail = sum(item["fail"] for item in days)
    typical = median(durations) if durations else None
    return {
        "days": days,
        "total_runs": total_ok + total_fail,
        "failed_runs": total_fail,
        "typical_duration_seconds": typical,
        "typical_duration_label": format_duration(typical),
    }


def _next_scheduled(
    sites: Dict[int, Dict[str, Any]],
    schedules: Sequence[Dict[str, Any]],
    now: datetime,
) -> Optional[Dict[str, Any]]:
    current = _as_utc(now) or datetime.now(timezone.utc)
    upcoming: List[Tuple[datetime, Dict[str, Any]]] = []
    for schedule in schedules:
        if not schedule.get("is_active"):
            continue
        nxt = _as_utc(schedule.get("next_run_at"))
        if nxt is None or nxt < current:
            continue
        upcoming.append((nxt, schedule))
    if not upcoming:
        return None
    nxt, schedule = min(upcoming, key=lambda item: item[0])
    project_id = int(schedule.get("project_id") or 0)
    name = site_name(sites.get(project_id) or {"id": project_id})
    kind = scan_type_label(schedule.get("scan_type") or schedule.get("audit_depth"))
    return {
        "title": f"{name} {kind}, {nxt.strftime('%d %b %H:%M')}",
        "href": "/schedule",
        "at": nxt.isoformat(),
    }


def _sort_jobs(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    band_rank = {"now": 0, "watch": 1, "later": 2}
    group_rank = {
        "failed": 0,
        "approvals": 1,
        "running": 2,
        "gaps": 3,
        "schedules": 4,
        "never": 5,
    }

    def _key(job: Dict[str, Any]) -> Tuple[int, int, str]:
        created = str(job.get("created_at") or "")
        return (
            band_rank.get(str(job.get("band")), 9),
            group_rank.get(str(job.get("group")), 9),
            created,
        )

    return sorted(jobs, key=_key)


def _job_age_hours(job: Dict[str, Any], now: datetime) -> Optional[float]:
    created = job.get("created_at")
    if not created:
        return None
    try:
        moment = _as_utc(datetime.fromisoformat(str(created).replace("Z", "+00:00")))
    except ValueError:
        return None
    if moment is None:
        return None
    current = _as_utc(now) or datetime.now(timezone.utc)
    return max(0.0, (current - moment).total_seconds() / 3600.0)


def build_ops_dashboard_payload(
    *,
    sites: Sequence[Dict[str, Any]],
    latest_audits: Sequence[Dict[str, Any]],
    window_audits: Sequence[Dict[str, Any]],
    previous_audits: Sequence[Dict[str, Any]],
    running_audits: Sequence[Dict[str, Any]],
    scenario_rows: Sequence[Dict[str, Any]],
    schedules: Sequence[Dict[str, Any]],
    deploy_requests: Sequence[Dict[str, Any]],
    connections: Dict[str, Any],
    now: datetime,
    window_days: int = 7,
    sla_hours: int = SLA_HOURS,
) -> Dict[str, Any]:
    """Project raw rows into the operations dashboard payload."""
    current = _as_utc(now) or datetime.now(timezone.utc)
    site_map = _sites_index(sites)
    latest = _latest_by_project(latest_audits)
    buckets = _bucket_scenarios(scenario_rows)
    interactions = _interaction_totals(buckets)
    if interactions["required"] <= 0:
        # Fall back to scenario totals on the latest completed audits.
        proven, required = _tracking_ratio(latest.values())
        interactions = {
            "accurate": proven,
            "untracked": max(0, required - proven),
            "mistracked": 0,
            "unused": 0,
            "required": required,
        }

    jobs = _sort_jobs(
        _build_scan_jobs(sites=site_map, latest=latest, running=running_audits, now=current)
        + _build_approval_jobs(sites=site_map, requests=deploy_requests, now=current)
        + _build_gap_jobs(sites=site_map, latest=latest, buckets=buckets, now=current)
        + _build_schedule_jobs(sites=site_map, schedules=schedules, now=current)
        + _build_never_inspected_jobs(sites, latest)
    )

    healthy = 0
    window_start = current - timedelta(days=window_days)
    for site in sites:
        audit = latest.get(int(site.get("id") or 0))
        if not audit:
            continue
        created = _as_utc(audit.get("created_date"))
        if created is None or created < window_start:
            continue
        status = _upper(audit.get("overall_status"))
        score = int(audit.get("health_score") or 0)
        if status == "PASS" or (status not in SCAN_FAIL_STATUSES and score >= HEALTHY_SCORE_MIN):
            healthy += 1

    total_sites = len(sites)
    proven, required = _tracking_ratio(latest.values())
    prev_proven, prev_required = _tracking_ratio(_latest_by_project(previous_audits).values())
    tracking_pct = _percent(proven, required)
    prev_pct = _percent(prev_proven, prev_required)
    delta = tracking_pct - prev_pct if prev_required else 0

    ages = [hours for hours in (_job_age_hours(job, current) for job in jobs) if hours is not None]
    typical_age = int(round(median(ages))) if ages else 0
    today = current.date()
    added_today = 0
    for job in jobs:
        created = job.get("created_at")
        if not created:
            continue
        try:
            moment = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
        except ValueError:
            continue
        if (_as_utc(moment) or moment).date() == today:
            added_today += 1

    urgent = [job for job in jobs if job.get("band") == "now"]
    longest = None
    longest_hours = 0.0
    for job in urgent:
        hours = _job_age_hours(job, current)
        if hours is not None and hours >= longest_hours:
            longest_hours = hours
            longest = job

    applied = 0
    verified = 0
    undone = 0
    window_start = current - timedelta(days=window_days)
    for row in deploy_requests:
        if _lower(row.get("action")) not in {"heal", "rollback", ""}:
            continue
        completed_at = _as_utc(row.get("run_completed_at") or row.get("updated_at"))
        if completed_at is None or completed_at < window_start:
            continue
        run_status = _lower(row.get("run_status"))
        if _lower(row.get("status")) != "approved" and run_status not in {
            "completed",
            "rolled_back",
            "failed",
        }:
            continue
        if run_status == "rolled_back":
            applied += 1
            undone += 1
        elif run_status == "completed":
            applied += 1
            verified += 1
        elif run_status == "failed":
            applied += 1

    scan_success = _scan_success_series(window_audits, now=current, window_days=window_days)
    platforms = _build_platform_cards(connections)
    healthy_platforms = sum(1 for card in platforms if card["tone"] == "ok")

    counts = {
        "all": len(jobs),
        "failed": sum(1 for job in jobs if job["group"] == "failed"),
        "approvals": sum(1 for job in jobs if job["group"] == "approvals"),
        "gaps": sum(1 for job in jobs if job["group"] == "gaps"),
        "schedules": sum(1 for job in jobs if job["group"] == "schedules"),
        "running": sum(1 for job in jobs if job["group"] == "running"),
        "never": sum(1 for job in jobs if job["group"] == "never"),
    }

    accurate = int(interactions.get("accurate") or 0)
    required_i = int(interactions.get("required") or 0)
    next_run = _next_scheduled(site_map, schedules, current)

    return {
        "window_days": window_days,
        "sla_hours": sla_hours,
        "refreshed_at": current.isoformat(),
        "hero": {
            "tracking_verified": {
                "percent": tracking_pct,
                "delta_pts": delta,
                "proven": proven,
                "required": required,
            },
            "sites_healthy": {
                "healthy": healthy,
                "total": total_sites,
                "not_recent": max(0, total_sites - healthy),
            },
            "jobs_open": {
                "total": len(jobs),
                "urgent": len(urgent),
                "typical_age_hours": typical_age,
                "added_today": added_today,
            },
            "longest_waiting": {
                "hours": int(round(longest_hours)) if longest_hours >= 1 else 0,
                "minutes": int(round(longest_hours * 60)),
                "label": format_hours_short(
                    datetime.fromisoformat(str(longest["created_at"]).replace("Z", "+00:00"))
                    if longest and longest.get("created_at")
                    else None,
                    current,
                )
                if longest
                else "0m",
                "sla_hours": sla_hours,
                "title": str((longest or {}).get("title") or ""),
                "requester": str((longest or {}).get("requester") or ""),
            },
            "fixes_that_worked": {
                "percent": _percent(verified, applied),
                "applied": applied,
                "verified": verified,
                "undone": undone,
            },
        },
        "scan_success": scan_success,
        "key_interactions": {
            "required": required_i,
            "accurate": accurate,
            "untracked": int(interactions.get("untracked") or 0),
            "mistracked": int(interactions.get("mistracked") or 0),
            "unused": int(interactions.get("unused") or 0),
            "percent_correct": _percent(accurate, required_i),
        },
        "platforms": platforms,
        "platforms_healthy": healthy_platforms,
        "jobs": jobs,
        "job_counts": counts,
        "next_scheduled": next_run,
    }


__all__ = [
    "SLA_HOURS",
    "build_ops_dashboard_payload",
    "format_age",
    "format_duration",
]
