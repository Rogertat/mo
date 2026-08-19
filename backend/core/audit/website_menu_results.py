"""Group audit scenario ``source_url`` values into a website-menu hierarchy.

Mirrors the "Results by website menu" report shape:
- **Home** — site root only (e.g. ``https://xerago.ai/``)
- **Loans → Personal Loan** — first path segment as section, second as leaf
- Metrics: Accurate / Mistracked / Dark Data / Unutilized (Johari labels)
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import unquote, urlsplit
from datetime import datetime, timezone

from core.audit.issue_counting import normalize_audit_url

# Johari-aligned labels (matches frontend/lib/scenario-status-display.ts).
_STATUS_BUCKET = {
    "PASS": "accurate",
    "WARN": "mistracked",
    "FAIL": "dark_data",
    "ORPHAN": "unutilized",
    "INFO": "not_present",
}

_HOME_PATHS = frozenset(
    {
        "",
        "/",
        "/index",
        "/index.html",
        "/index.htm",
        "/home",
        "/home.html",
        "/home.htm",
        "/default.html",
        "/default.htm",
    }
)


@dataclass
class _PageBucket:
    urls: set = field(default_factory=set)
    interactions: int = 0
    accurate: int = 0
    mistracked: int = 0
    dark_data: int = 0
    unutilized: int = 0
    not_present: int = 0
    unknown: int = 0

    def add_scenario(self, url: str, status: str) -> None:
        self.urls.add(url)
        self.interactions += 1
        bucket = _STATUS_BUCKET.get((status or "").strip().upper())
        if bucket == "accurate":
            self.accurate += 1
        elif bucket == "mistracked":
            self.mistracked += 1
        elif bucket == "dark_data":
            self.dark_data += 1
        elif bucket == "unutilized":
            self.unutilized += 1
        elif bucket == "not_present":
            self.not_present += 1
        else:
            self.unknown += 1

    def merge(self, other: "_PageBucket") -> None:
        self.urls |= other.urls
        self.interactions += other.interactions
        self.accurate += other.accurate
        self.mistracked += other.mistracked
        self.dark_data += other.dark_data
        self.unutilized += other.unutilized
        self.not_present += other.not_present
        self.unknown += other.unknown


def humanize_menu_label(segment: str) -> str:
    """``personal-loan`` / ``credit_cards`` → ``Personal Loan`` / ``Credit Cards``."""
    text = unquote(str(segment or "").strip())
    if not text:
        return "Untitled"
    text = text.replace("-", " ").replace("_", " ")
    parts: List[str] = []
    for token in text.split():
        if not token:
            continue
        # Keep short acronyms (e.g. AI, FAQ) uppercased when already upper.
        if token.isupper() and len(token) <= 4:
            parts.append(token)
        else:
            parts.append(token[:1].upper() + token[1:].lower())
    return " ".join(parts) if parts else "Untitled"


def _path_for_menu(normalized_url: str) -> str:
    parts = urlsplit(normalized_url)
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return path or "/"


def _is_home_path(path: str) -> bool:
    lowered = (path or "/").strip().lower()
    if lowered in _HOME_PATHS:
        return True
    # Single-segment soft home aliases sometimes used as landing pages.
    return lowered in {"/home-page", "/homepage", "/landing"}


def classify_url_menu_path(normalized_url: str) -> Tuple[str, ...]:
    """Return menu path keys for a URL.

    - Home root → ``("home",)``
    - ``/loans/personal-loan/...`` → ``("loans", "personal-loan")``
    - ``/loans`` → ``("loans",)``  (section leaf; no child)
    Deeper segments collapse under the second level (screenshot is 2 deep).
    """
    path = _path_for_menu(normalized_url)

    if _is_home_path(path):
        return ("home",)

    segments = [unquote(s) for s in path.split("/") if s]
    if not segments:
        return ("home",)

    # Ignore common locale / language prefixes so /en/loans/... → loans
    if len(segments) >= 2 and len(segments[0]) in (2, 5) and segments[0].replace("-", "").isalpha():
        maybe_locale = segments[0].lower().replace("_", "-")
        if len(maybe_locale) == 2 or (
            len(maybe_locale) == 5 and maybe_locale[2] == "-"
        ):
            segments = segments[1:]

    if not segments:
        return ("home",)

    section = segments[0].lower()
    if len(segments) == 1:
        return (section,)
    child = segments[1].lower()
    return (section, child)


def _metrics_dict(bucket: _PageBucket, *, include_pages: bool) -> Dict[str, Any]:
    johari = bucket.accurate + bucket.mistracked + bucket.dark_data + bucket.unutilized
    # State distribution uses Johari four (screenshot); Not Present tracked separately.
    dist_total = max(johari, 1)
    out: Dict[str, Any] = {
        "urls": len(bucket.urls),
        "interactions": bucket.interactions,
        "accurate": bucket.accurate,
        "mistracked": bucket.mistracked,
        "dark_data": bucket.dark_data,
        "unutilized": bucket.unutilized,
        "not_present": bucket.not_present,
        "unknown": bucket.unknown,
        "state_distribution": {
            "accurate": round(100.0 * bucket.accurate / dist_total, 1) if johari else 0.0,
            "mistracked": round(100.0 * bucket.mistracked / dist_total, 1) if johari else 0.0,
            "dark_data": round(100.0 * bucket.dark_data / dist_total, 1) if johari else 0.0,
            "unutilized": round(100.0 * bucket.unutilized / dist_total, 1) if johari else 0.0,
        },
    }
    if include_pages:
        out["pages"] = sorted(bucket.urls)
    return out


def _section_subtitle(label: str, children: Sequence[Dict[str, Any]]) -> str:
    if not children:
        return f"{label} pages"
    child_labels = [str(c.get("label") or "") for c in children[:3] if c.get("label")]
    if not child_labels:
        return f"{label} pages"
    joined = ", ".join(child_labels)
    if len(children) > 3:
        joined = f"{joined}, …"
    return joined


def build_website_menu_tree(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
    include_pages: bool = True,
    max_pages_per_node: Optional[int] = None,
) -> Dict[str, Any]:
    """Build nested menu JSON from scenario rows (``source_url`` + ``status``)."""
    home_url = normalize_audit_url(audit_url) if audit_url else ""
    home_host = ""
    if home_url:
        host = urlsplit(home_url).netloc.lower()
        home_host = host[4:] if host.startswith("www.") else host

    # leaf_key -> bucket  where leaf_key is ("home",) or ("loans",) or ("loans","personal-loan")
    leaves: Dict[Tuple[str, ...], _PageBucket] = defaultdict(_PageBucket)

    for scenario in scenarios or []:
        raw_url = getattr(scenario, "source_url", None) or audit_url or ""
        if isinstance(scenario, dict):
            raw_url = scenario.get("source_url") or audit_url or ""
            status = str(scenario.get("status") or "")
        else:
            status = str(getattr(scenario, "status", "") or "")
        if not raw_url:
            continue
        normalized = normalize_audit_url(str(raw_url))
        path_key = classify_url_menu_path(normalized)
        leaves[path_key].add_scenario(normalized, status)

    # Build section → children
    sections: Dict[str, Dict[str, Any]] = {}
    section_buckets: Dict[str, _PageBucket] = defaultdict(_PageBucket)

    for path_key, bucket in leaves.items():
        section = path_key[0]
        section_buckets[section].merge(bucket)

        if section not in sections:
            if section == "home":
                label = "Home"
                subtitle = home_host or humanize_menu_label(section)
            else:
                label = humanize_menu_label(section)
                subtitle = ""
            sections[section] = {
                "key": section,
                "label": label,
                "subtitle": subtitle,
                "children": [],
            }

        if len(path_key) == 1:
            # Leaf is the section itself (e.g. /loans with no child, or Home).
            # Metrics live on the section node; no child row.
            continue

        child_key = path_key[1]
        child_node = {
            "key": f"{section}/{child_key}",
            "label": humanize_menu_label(child_key),
            "subtitle": "",
            **_metrics_dict(bucket, include_pages=include_pages),
            "children": [],
        }
        if include_pages and max_pages_per_node is not None:
            pages = child_node.get("pages") or []
            child_node["pages"] = pages[: max(0, int(max_pages_per_node))]
            child_node["pages_truncated"] = max(0, len(pages) - len(child_node["pages"]))
        sections[section]["children"].append(child_node)

    # Attach aggregated metrics to each section, then sort by URL count desc.
    menu: List[Dict[str, Any]] = []
    all_bucket = _PageBucket()

    for section_key, node in sections.items():
        bucket = section_buckets[section_key]
        all_bucket.merge(bucket)
        # Children: most URLs first, then label for stable ties.
        children = sorted(
            node["children"],
            key=lambda c: (
                -int(c.get("urls") or 0),
                str(c.get("label") or "").lower(),
            ),
        )
        metrics = _metrics_dict(bucket, include_pages=include_pages and not children)
        if include_pages and children:
            # Parent keeps url/interaction totals; page lists live on children.
            metrics.pop("pages", None)
        if include_pages and max_pages_per_node is not None and "pages" in metrics:
            pages = metrics["pages"]
            metrics["pages"] = pages[: max(0, int(max_pages_per_node))]
            metrics["pages_truncated"] = max(0, len(pages) - len(metrics["pages"]))

        if section_key == "home":
            node["subtitle"] = home_host or node.get("subtitle") or "Home"
        elif children:
            node["subtitle"] = _section_subtitle(str(node["label"]), children)
        else:
            node["subtitle"] = node.get("subtitle") or f"{node['label']} pages"

        menu.append(
            {
                **node,
                **metrics,
                "children": children,
            }
        )

    # Top-level sections: most URLs first (descending), label tie-break.
    menu.sort(
        key=lambda n: (
            -int(n.get("urls") or 0),
            str(n.get("label") or "").lower(),
        )
    )

    return {
        "audit_id": audit_id,
        "audit_url": home_url or audit_url,
        "home_host": home_host,
        "totals": _metrics_dict(all_bucket, include_pages=False),
        "menu": menu,
    }


def _label_metrics_node(node: Dict[str, Any]) -> Dict[str, Any]:
    """Label + menu-table counts (no page URL lists)."""
    children_raw = node.get("children") if isinstance(node.get("children"), list) else []
    children = [
        _label_metrics_node(child)
        for child in children_raw
        if isinstance(child, dict)
    ]
    return {
        "key": node.get("key"),
        "label": node.get("label"),
        "subtitle": node.get("subtitle") or "",
        "urls": node.get("urls") or 0,
        "interactions": node.get("interactions") or 0,
        "accurate": node.get("accurate") or 0,
        "mistracked": node.get("mistracked") or 0,
        "dark_data": node.get("dark_data") or 0,
        "unutilized": node.get("unutilized") or 0,
        "not_present": node.get("not_present") or 0,
        "unknown": node.get("unknown") or 0,
        "state_distribution": node.get("state_distribution")
        or {
            "accurate": 0.0,
            "mistracked": 0.0,
            "dark_data": 0.0,
            "unutilized": 0.0,
        },
        "children": children,
    }


def _stage_duration_seconds(stage: Any) -> Optional[float]:
    if not isinstance(stage, dict):
        return None
    seconds = stage.get("duration_seconds")
    if seconds is not None:
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            value = None
        if value is not None and value > 0:
            return value
    millis = stage.get("duration_ms")
    if millis is None:
        return None
    try:
        value = float(millis) / 1000.0
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _parse_compact_duration_seconds(raw: Any) -> Optional[float]:
    value = str(raw or "").strip().lower()
    if not value:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?s", value):
        try:
            parsed = float(value[:-1])
        except (TypeError, ValueError):
            return None
        return parsed if parsed > 0 else None
    hours = re.search(r"(\d+(?:\.\d+)?)\s*h(?:r|ours?)?", value)
    minutes = re.search(r"(\d+(?:\.\d+)?)\s*m(?:in(?:ute)?s?)?", value)
    seconds = re.search(r"(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?", value)
    if hours is None and minutes is None and seconds is None:
        return None
    total = 0.0
    try:
        if hours is not None:
            total += float(hours.group(1)) * 3600.0
        if minutes is not None:
            total += float(minutes.group(1)) * 60.0
        if seconds is not None:
            total += float(seconds.group(1))
    except (TypeError, ValueError):
        return None
    return total if total > 0 else None


def _as_aware_utc(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _first_aware_utc(*values: Any) -> Optional[datetime]:
    for value in values:
        parsed = _as_aware_utc(value)
        if parsed is not None:
            return parsed
    return None


def _scenario_created_at(scenario: Any) -> Optional[datetime]:
    if isinstance(scenario, dict):
        return _as_aware_utc(scenario.get("created_date"))
    return _as_aware_utc(getattr(scenario, "created_date", None))


def _latest_scenario_created(scenarios: Optional[Iterable[Any]]) -> Optional[datetime]:
    latest: Optional[datetime] = None
    for scenario in scenarios or []:
        created = _scenario_created_at(scenario)
        if created is None:
            continue
        if latest is None or created > latest:
            latest = created
    return latest


def _earliest_run_audit_move_at(technical: dict) -> Optional[datetime]:
    moves = technical.get("run_audit_moves")
    if not isinstance(moves, list):
        return None
    earliest: Optional[datetime] = None
    for move in moves:
        if not isinstance(move, dict):
            continue
        parsed = _as_aware_utc(move.get("at") or move.get("ts"))
        if parsed is None:
            continue
        if earliest is None or parsed < earliest:
            earliest = parsed
    return earliest


def _resolve_run_audit_wall_clock_seconds(
    audit: Any,
    *,
    scenarios: Optional[Iterable[Any]] = None,
) -> Optional[float]:
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        technical = {}
    metrics = getattr(audit, "performance_metrics", None) or {}
    if not isinstance(metrics, dict):
        metrics = {}
    total_metrics = metrics.get("total") if isinstance(metrics.get("total"), dict) else {}

    start = _first_aware_utc(
        technical.get("run_audit_started_at"),
        _earliest_run_audit_move_at(technical),
    )
    if start is None:
        return None

    end = _first_aware_utc(
        technical.get("run_audit_finished_at"),
        technical.get("run_audit_last_progress_at"),
        getattr(audit, "last_progress_at", None),
        total_metrics.get("ended_at"),
        _latest_scenario_created(scenarios),
    )
    if end is None or end < start:
        return None
    delta = (end - start).total_seconds()
    return delta if delta > 0 else 1.0


def resolve_audit_duration_seconds(
    audit: Any,
    *,
    scenarios: Optional[Iterable[Any]] = None,
) -> Optional[float]:
    """Wall-clock audit runtime for the Diagnosis On card (Adobe, GTM, and AEP)."""
    evidence = getattr(audit, "evidence_summary", None) or {}
    if not isinstance(evidence, dict):
        evidence = {}
    metrics = getattr(audit, "performance_metrics", None) or {}
    if not isinstance(metrics, dict):
        metrics = {}
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        technical = {}
    total_metrics = metrics.get("total") if isinstance(metrics.get("total"), dict) else {}

    from_run_audit = _resolve_run_audit_wall_clock_seconds(audit, scenarios=scenarios)
    if from_run_audit is not None:
        return from_run_audit

    evidence_duration = evidence.get("duration_seconds")
    try:
        if evidence_duration is not None and float(evidence_duration) > 0:
            return float(evidence_duration)
    except (TypeError, ValueError):
        pass

    total = _stage_duration_seconds(total_metrics)
    audit_sec = _stage_duration_seconds(metrics.get("audit")) or 0.0
    diagnosis_sec = _stage_duration_seconds(metrics.get("diagnosis")) or 0.0
    stage_sum = audit_sec + diagnosis_sec
    if total_metrics.get("includes_auto_heal") and stage_sum > 0:
        return stage_sum
    if total:
        return total
    if stage_sum > 0:
        return stage_sum

    scanning = _parse_compact_duration_seconds(evidence.get("scanning_time"))
    if scanning:
        return scanning

    start = _first_aware_utc(
        technical.get("run_audit_started_at"),
        total_metrics.get("started_at"),
        metrics.get("workflow_started_at"),
        getattr(audit, "created_date", None),
    )
    end = _first_aware_utc(
        technical.get("run_audit_finished_at"),
        technical.get("run_audit_last_progress_at"),
        getattr(audit, "last_progress_at", None),
        getattr(audit, "updated_date", None),
        total_metrics.get("ended_at"),
        _latest_scenario_created(scenarios),
    )
    if start and end and end >= start:
        delta = (end - start).total_seconds()
        return delta if delta > 0 else 1.0
    return None


def stamp_audit_duration(
    audit: Any,
    *,
    scenarios: Optional[Iterable[Any]] = None,
) -> Optional[float]:
    """Persist duration_seconds / scanning_time when missing (all platforms)."""
    from core.audit.workflow_timing import format_duration_compact

    duration = resolve_audit_duration_seconds(audit, scenarios=scenarios)
    if duration is None:
        return None
    evidence = dict(getattr(audit, "evidence_summary", None) or {})
    evidence["duration_seconds"] = round(float(duration), 3)
    evidence["scanning_time"] = format_duration_compact(duration)
    audit.evidence_summary = evidence
    return duration


def _scenario_status(scenario: Any) -> str:
    if isinstance(scenario, dict):
        return str(scenario.get("status") or "").strip().upper()
    return str(getattr(scenario, "status", "") or "").strip().upper()


def _scenario_source_url(scenario: Any, fallback: str = "") -> str:
    if isinstance(scenario, dict):
        raw = scenario.get("source_url") or fallback
    else:
        raw = getattr(scenario, "source_url", None) or fallback
    return str(raw or "").strip()


_ISSUE_STATUSES = frozenset({"FAIL", "WARN", "ORPHAN", "FAILED"})
_DISPLAY_TIER_KEYS = ("tier_1", "tier_2", "tier_3")
_TIER_LOOKUP_ORDER = ("tier_1", "tier_2", "tier_3", "not_applicable")


def _scenario_filter_row(scenario: Any) -> Dict[str, Any]:
    if isinstance(scenario, dict):
        return scenario
    keys = (
        "status",
        "interaction_filter_key",
        "final_interaction_filter_key",
        "detected_interaction_filter_key",
        "runtime_interaction_filter_key",
        "scenario_id",
        "scenario_title",
        "tracking_event",
        "category",
        "details",
        "detail",
        "ui_details",
    )
    return {key: getattr(scenario, key, None) for key in keys}


def _tier_lookup_aliases(cleaned: str) -> list[str]:
    keys = [cleaned]
    if cleaned == "page_view":
        keys.append("page_load")
    elif cleaned == "page_load":
        keys.append("page_view")
    return keys


def _resolve_issue_tier_key(by_tier: Dict[str, Any], interaction_key: str) -> Optional[str]:
    cleaned = str(interaction_key or "").strip().lower()
    if not cleaned:
        return None
    aliases = _tier_lookup_aliases(cleaned)
    for tier_key in _TIER_LOOKUP_ORDER:
        keys = by_tier.get(tier_key)
        if not isinstance(keys, list):
            continue
        lowered = {str(item or "").strip().lower() for item in keys}
        if any(alias in lowered for alias in aliases):
            return tier_key
    return None


def _count_issues_by_tier(audit: Any, scenarios: Iterable[Any]) -> Dict[str, int]:
    counts = {key: 0 for key in _DISPLAY_TIER_KEYS}
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        technical = {}
    mode = str(technical.get("interaction_scope_mode") or "").strip().lower()
    if mode == "default":
        return counts
    by_tier = technical.get("interaction_scope_by_tier")
    if not isinstance(by_tier, dict) or not by_tier:
        return counts
    for scenario in scenarios:
        status = _scenario_status(scenario)
        if status not in _ISSUE_STATUSES:
            continue
        key = _resolved_interaction_filter_key(_scenario_filter_row(scenario))
        tier = _resolve_issue_tier_key(by_tier, key)
        if tier in counts:
            counts[tier] += 1
    return counts


def build_diagnostic_boxes(
    *,
    audit: Any,
    scenarios: Iterable[Any],
) -> Dict[str, Any]:
    """Nine Diagnostic UI boxes: score / pages / issues / date + Johari cards."""
    scenario_list = list(scenarios or [])
    accurate = mistracked = dark_data = unutilized = 0
    unique_urls: set = set()
    audit_url = str(getattr(audit, "url", "") or "")

    for scenario in scenario_list:
        status = _scenario_status(scenario)
        if status == "PASS":
            accurate += 1
        elif status == "WARN":
            mistracked += 1
        elif status == "FAIL":
            dark_data += 1
        elif status == "ORPHAN":
            unutilized += 1

        raw_url = _scenario_source_url(scenario, audit_url)
        if raw_url:
            unique_urls.add(normalize_audit_url(raw_url))

    overview = accurate + mistracked + dark_data + unutilized
    total_issues_found = mistracked + dark_data + unutilized
    issues_by_tier = _count_issues_by_tier(audit, scenario_list)

    evidence = getattr(audit, "evidence_summary", None) or {}
    if not isinstance(evidence, dict):
        evidence = {}
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        technical = {}
    coverage = evidence.get("coverage_summary") or technical.get("coverage_summary") or {}
    if not isinstance(coverage, dict):
        coverage = {}
    requested_urls = technical.get("requested_urls")
    requested_count = len(requested_urls) if isinstance(requested_urls, list) else 0

    total_pages_scanned = (
        int(evidence.get("requested_pages") or 0)
        or int(evidence.get("total_pages_scanned") or 0)
        or int(coverage.get("urls_declared") or 0)
        or requested_count
        or len(unique_urls)
    )

    health = getattr(audit, "health_score", None)
    try:
        diagnostic_score = int(health) if health is not None else None
    except (TypeError, ValueError):
        diagnostic_score = None

    created = getattr(audit, "created_date", None)
    started = _first_aware_utc(
        technical.get("run_audit_started_at"),
        _earliest_run_audit_move_at(technical),
        created,
    )
    finished = _first_aware_utc(
        technical.get("run_audit_finished_at"),
        technical.get("run_audit_last_progress_at"),
        getattr(audit, "last_progress_at", None),
    )
    diagnosis_on = started.isoformat() if started is not None else None
    diagnosis_started_at = diagnosis_on
    diagnosis_finished_at = finished.isoformat() if finished is not None else None
    duration_seconds = resolve_audit_duration_seconds(audit, scenarios=scenario_list)
    if duration_seconds is not None:
        duration_seconds = round(float(duration_seconds), 3)

    overall_status = str(getattr(audit, "overall_status", "") or "").strip() or None

    return {
        "diagnostic_score": diagnostic_score,
        "diagnostic_score_out_of": 100,
        "overall_status": overall_status,
        "total_pages_scanned": total_pages_scanned,
        "total_issues_found": total_issues_found,
        "issues_by_tier": issues_by_tier,
        "diagnosis_on": diagnosis_on,
        "diagnosis_started_at": diagnosis_started_at,
        "diagnosis_finished_at": diagnosis_finished_at,
        "diagnosis_duration_seconds": duration_seconds,
        "overview": overview,
        "accurate": accurate,
        "mistracked": mistracked,
        "dark_data": dark_data,
        "unutilized": unutilized,
    }


def _tier_scope_snapshot(audit: Any) -> Dict[str, Any]:
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        technical = {}
    out: Dict[str, Any] = {
        "interaction_scope_mode": None,
        "interaction_scope_tier_keys": None,
        "interaction_scope_by_tier": None,
    }
    mode = str(technical.get("interaction_scope_mode") or "").strip().lower()
    if mode:
        out["interaction_scope_mode"] = mode
    keys = technical.get("interaction_scope_tier_keys")
    if isinstance(keys, list) and keys:
        out["interaction_scope_tier_keys"] = [
            str(key).strip() for key in keys if str(key).strip()
        ]
    by_tier = technical.get("interaction_scope_by_tier")
    if isinstance(by_tier, dict) and by_tier:
        out["interaction_scope_by_tier"] = by_tier
    return out


def _resolve_menu_scenarios(audit: Any, scenarios: Iterable[Any]) -> List[Any]:
    """Tag Scan Diagnostic uses mapping items (including observed), not page probes."""
    if audit is not None:
        try:
            from core.audit.tag_scan.xdr_mapper import tag_scan_scenarios_from_audit

            tag_rows = tag_scan_scenarios_from_audit(audit)
        except Exception:
            tag_rows = []
        if tag_rows:
            return tag_rows
    return list(scenarios or [])


def build_website_menu_labels(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
    audit: Any = None,
) -> Dict[str, Any]:
    """Labels + menu counts + Diagnostic boxes (page URLs stay on /urls)."""
    scenario_list = _resolve_menu_scenarios(audit, scenarios)
    tree = build_website_menu_tree(
        audit_id=audit_id,
        audit_url=audit_url,
        scenarios=scenario_list,
        include_pages=False,
    )
    audit_obj = audit
    if audit_obj is None:
        # Minimal stand-in when callers only pass id/url (tests).
        audit_obj = type(
            "_AuditLite",
            (),
            {
                "url": audit_url,
                "health_score": None,
                "overall_status": None,
                "created_date": None,
                "last_progress_at": None,
                "evidence_summary": {},
                "technical_details": {},
                "performance_metrics": {},
            },
        )()

    totals = tree.get("totals") if isinstance(tree.get("totals"), dict) else {}
    all_row = {
        "key": "all",
        "label": "All",
        "subtitle": "Every menu section in this audit",
        "urls": totals.get("urls") or 0,
        "interactions": totals.get("interactions") or 0,
        "accurate": totals.get("accurate") or 0,
        "mistracked": totals.get("mistracked") or 0,
        "dark_data": totals.get("dark_data") or 0,
        "unutilized": totals.get("unutilized") or 0,
        "not_present": totals.get("not_present") or 0,
        "unknown": totals.get("unknown") or 0,
        "state_distribution": totals.get("state_distribution")
        or {
            "accurate": 0.0,
            "mistracked": 0.0,
            "dark_data": 0.0,
            "unutilized": 0.0,
        },
    }

    snapshot = _tier_scope_snapshot(audit_obj)
    return {
        "audit_id": tree["audit_id"],
        "audit_url": tree["audit_url"],
        "home_host": tree["home_host"],
        "boxes": build_diagnostic_boxes(audit=audit_obj, scenarios=scenario_list),
        "totals": all_row,
        "labels": [_label_metrics_node(node) for node in tree["menu"]],
        "interaction_scope_mode": snapshot["interaction_scope_mode"],
        "interaction_scope_tier_keys": snapshot["interaction_scope_tier_keys"],
        "interaction_scope_by_tier": snapshot["interaction_scope_by_tier"],
    }


def _normalize_label_query(raw: str) -> str:
    text = unquote(str(raw or "").strip())
    text = text.replace("\\", "/").strip("/")
    return text


def _label_matches(node: Dict[str, Any], query: str) -> bool:
    """Match by menu key, display label, or trailing child segment (case-insensitive)."""
    q = _normalize_label_query(query).lower().replace("_", "-").replace(" ", "-")
    if not q:
        return False
    key = str(node.get("key") or "").strip().lower()
    label = str(node.get("label") or "").strip().lower().replace("_", "-").replace(" ", "-")
    if q == key or q == label:
        return True
    # Allow "personal-loan" to match "loans/personal-loan"
    if "/" not in q and "/" in key and key.endswith(f"/{q}"):
        return True
    # Allow humanized "Personal Loan" already normalized above
    return False


_ISSUE_TYPE_BY_STATUS = {
    "PASS": "Accurate",
    "WARN": "Mistracked",
    "FAIL": "Dark Data",
    "ORPHAN": "Unutilized",
    "INFO": "Not Present",
}


def _scenario_as_dict(scenario: Any) -> Dict[str, Any]:
    if isinstance(scenario, dict):
        out = dict(scenario)
    else:
        out = {}
        if hasattr(scenario, "model_dump"):
            try:
                dumped = scenario.model_dump()
                if isinstance(dumped, dict):
                    out.update(dumped)
            except Exception:
                pass
        for key in (
            "id",
            "audit_id",
            "scenario_id",
            "scenario_title",
            "status",
            "evidence",
            "details",
            "recommendation",
            "source_url",
            "interaction_filter_key",
            "category",
            "ui_details",
            "element_metadata",
            "created_date",
            "gap_code",
            "expected_contract",
            "observed_contract",
            "prescriptive_mode",
            "gap_details",
            "detected_interaction_filter_key",
            "runtime_interaction_filter_key",
            "final_interaction_filter_key",
        ):
            if not hasattr(scenario, key):
                continue
            value = getattr(scenario, key)
            if key not in out or out.get(key) in (None, ""):
                if value is not None:
                    out[key] = value
    return out


def _nonempty_text(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text in ("—", "-", "Not Applicable", "None"):
        return ""
    return text


def _is_raw_beacon_text(text: str) -> bool:
    lowered = str(text or "").strip().lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def _looks_like_url(text: str) -> bool:
    lowered = str(text or "").strip().lower()
    if not lowered:
        return False
    return (
        _is_raw_beacon_text(lowered)
        or lowered.startswith("www.")
        or "://" in lowered
    )


_FILTER_KEY_HINTS = (
    "button_click",
    "form_submit",
    "page_load",
    "page_view",
    "click_phone",
    "signup",
    "scroll",
    "hover",
    "video",
    "search",
    "form",
    "cta",
)


def _blob_has_token(blob: str, token: str) -> bool:
    return re.search(
        rf"(?:^|[^a-z0-9]){re.escape(token)}(?:[^a-z0-9]|$)",
        blob,
    ) is not None


def _resolved_interaction_filter_key(row: Dict[str, Any]) -> str:
    """Taxonomy key for Interaction Type / tier markers — never a page URL."""
    for key in (
        "interaction_filter_key",
        "final_interaction_filter_key",
        "detected_interaction_filter_key",
        "runtime_interaction_filter_key",
    ):
        raw = str(row.get(key) or "").strip()
        if raw and not _looks_like_url(raw):
            return raw.lower()

    blob = " ".join(
        str(row.get(key) or "")
        for key in (
            "scenario_id",
            "scenario_title",
            "tracking_event",
            "category",
            "details",
            "detail",
            "ui_details",
        )
    ).lower().replace("-", "_")
    for token in _FILTER_KEY_HINTS:
        if _blob_has_token(blob, token):
            return "page_load" if token == "page_view" else token
    if "after load" in blob or "page view" in blob:
        return "page_load"
    return ""


def _is_accurate_status(status: Any) -> bool:
    return str(status or "").strip().upper() in ("PASS", "PASSED", "SUCCESS")


def _control_label(row: Dict[str, Any]) -> str:
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    for key in (
        "control_label",
        "interaction_label",
        "display_label",
        "cta_label",
        "label",
    ):
        text = _nonempty_text(meta.get(key))
        if text:
            return text
    return _nonempty_text(row.get("interaction_type"))


def _inferred_beacon_label(row: Dict[str, Any]) -> Optional[str]:
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    contract = row.get("expected_contract") if isinstance(row.get("expected_contract"), dict) else {}
    if not contract and isinstance(meta.get("expected_contract"), dict):
        contract = meta.get("expected_contract") or {}
    blob = " ".join(
        str(value or "")
        for value in (
            meta.get("platform"),
            meta.get("platform_id"),
            contract.get("platform") if isinstance(contract, dict) else "",
            row.get("scenario_id"),
            row.get("scenario_title"),
            row.get("category"),
            row.get("interaction_type"),
            row.get("audit_type"),
            row.get("analytics_tool"),
        )
    ).lower()
    if "aep" in blob or "websdk" in blob:
        return "AEP"
    if "launch" in blob or "adobe" in blob:
        return "Adobe Analytics"
    if "gtm" in blob or "ga4" in blob:
        return "GTM/GA4"
    return None


def _platform_beacon_label(row: Dict[str, Any]) -> str:
    return _inferred_beacon_label(row) or "GTM/GA4"


_BEACON_PRODUCT_RE = re.compile(r"GTM/GA4|Adobe Analytics|AEP Web SDK", re.I)


def _rewrite_detail_beacon_label(text: str, row: Dict[str, Any]) -> str:
    inferred = _inferred_beacon_label(row)
    if not text or not inferred:
        return text
    return _BEACON_PRODUCT_RE.sub(inferred, text)


def _detail_fallback(row: Dict[str, Any]) -> str:
    status = str(row.get("status") or "").strip().upper()
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    blob = f"{filter_key} {scenario_id} {row.get('interaction_type') or ''}".lower()
    is_page_load = filter_key in ("page_load", "page_view") or "page_load" in blob or "page_view" in blob
    label = _control_label(row)
    beacon = _platform_beacon_label(row)

    if is_page_load:
        if status in ("FAIL", "FAILED"):
            return f"No {beacon} page view beacon observed after load."
        if status in ("PASS", "PASSED", "SUCCESS"):
            return f"{beacon} page view beacon observed."
        if status == "WARN":
            return f"{beacon} page view was observed, but the payload is incomplete."

    if status in ("FAIL", "FAILED"):
        if label:
            return f"No {beacon} beacon observed after '{label}'."
        return f"No {beacon} beacon observed after this interaction."
    if status in ("PASS", "PASSED", "SUCCESS"):
        if label:
            return f"{beacon} beacon observed after '{label}'."
        return f"{beacon} beacon observed after this interaction."
    if status == "WARN" and label:
        return f"{beacon} tracking after '{label}' does not match the expected event."
    return ""


def _usable_detail_text(text: str, *, accurate: bool) -> str:
    if not text:
        return ""
    if accurate and _is_raw_beacon_text(text):
        return ""
    return text


def _is_tag_scan_row(row: Dict[str, Any]) -> bool:
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    return bool(meta.get("tag_scan"))


def _detail_display(row: Dict[str, Any]) -> Optional[str]:
    if _is_tag_scan_row(row):
        return None
    accurate = _is_accurate_status(row.get("status"))
    for key in ("ui_details", "details", "detail"):
        text = _usable_detail_text(_nonempty_text(row.get(key)), accurate=accurate)
        if text:
            return _rewrite_detail_beacon_label(text, row)
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    for key in ("ui_details", "details", "detail_summary"):
        text = _usable_detail_text(_nonempty_text(meta.get(key)), accurate=accurate)
        if text:
            return _rewrite_detail_beacon_label(text, row)
    if not accurate:
        evidence = row.get("evidence") or []
        if isinstance(evidence, list):
            for item in evidence:
                text = _nonempty_text(item)
                if text.startswith("__METADATA_") or text.startswith("{") or text.startswith("["):
                    continue
                if text and not _is_raw_beacon_text(text):
                    return _rewrite_detail_beacon_label(text, row)
    fallback = _detail_fallback(row)
    return fallback or None


def _interaction_type_label(row: Dict[str, Any]) -> str:
    key = _resolved_interaction_filter_key(row)
    if key:
        return humanize_menu_label(key.replace("_", "-"))

    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    for field in (
        "interaction_label",
        "control_label",
        "display_label",
        "label",
        "cta_label",
    ):
        value = _nonempty_text(meta.get(field))
        if value and not _looks_like_url(value):
            return value

    category = _nonempty_text(row.get("category"))
    if category and not _looks_like_url(category):
        return humanize_menu_label(category.replace("_", "-"))

    title = _nonempty_text(row.get("scenario_title"))
    if title and not _looks_like_url(title):
        return title
    return "—"


def _metadata_display(row: Dict[str, Any]) -> str:
    """CTA element text for the Metadata column; page URL only for page-load."""
    meta = row.get("element_metadata") if isinstance(row.get("element_metadata"), dict) else {}
    for key in (
        "control_label",
        "cta_label",
        "text",
        "inner_text",
        "display_label",
        "interaction_label",
        "metadata_summary",
        "metadata",
        "section_label",
    ):
        text = _nonempty_text(meta.get(key))
        if text and not _looks_like_url(text):
            return text
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    if filter_key in ("page_load", "page_view"):
        page_url = _nonempty_text(meta.get("page_url"))
        if page_url:
            return page_url
    return "Not Applicable"


def serialize_scenario_result(scenario: Any) -> Dict[str, Any]:
    """One Diagnostic table row (interaction / tracking event / issue type / fix)."""
    from core.audit.prescriptive_audit_fields import enrich_scenario_api_dict

    enriched = enrich_scenario_api_dict(_scenario_as_dict(scenario))
    status = str(enriched.get("status") or "").strip().upper()
    title = str(enriched.get("scenario_title") or "").strip()
    details = _detail_display(enriched)
    recommendation = enriched.get("recommendation") or ""
    created = enriched.get("created_date")
    if created is not None and hasattr(created, "isoformat"):
        created = created.isoformat()

    return {
        "id": enriched.get("id"),
        "scenario_id": enriched.get("scenario_id"),
        "scenario_title": title,
        "tracking_event": title,
        "status": status or None,
        "issue_type": (
            str(enriched.get("issue_type") or "").strip()
            or _ISSUE_TYPE_BY_STATUS.get(status, status or "—")
        ),
        "interaction_type": _interaction_type_label(enriched),
        "interaction_filter_key": _resolved_interaction_filter_key(enriched)
        or enriched.get("interaction_filter_key")
        or enriched.get("final_interaction_filter_key"),
        "metadata": _metadata_display(enriched),
        "detail": details if details not in (None, "") else None,
        "details": details,
        "technical_fix": recommendation,
        "recommendation": recommendation,
        "evidence": enriched.get("evidence") or [],
        "category": enriched.get("category"),
        "ui_details": enriched.get("ui_details"),
        "element_metadata": enriched.get("element_metadata"),
        "gap_code": enriched.get("gap_code"),
        "expected_contract": enriched.get("expected_contract"),
        "observed_contract": enriched.get("observed_contract"),
        "gap_details": enriched.get("gap_details"),
        "prescriptive_mode": enriched.get("prescriptive_mode"),
        "source_url": enriched.get("source_url"),
        "created_date": created,
    }


def _empty_url_counts() -> Dict[str, int]:
    return {
        "interactions": 0,
        "accurate": 0,
        "mistracked": 0,
        "dark_data": 0,
        "unutilized": 0,
        "not_present": 0,
        "unknown": 0,
    }


def _count_status_into(counts: Dict[str, int], status: str) -> None:
    counts["interactions"] += 1
    bucket = _STATUS_BUCKET.get((status or "").strip().upper())
    if bucket in counts:
        counts[bucket] += 1
    else:
        counts["unknown"] += 1


def build_page_results(
    *,
    page_urls: Sequence[str],
    scenarios: Iterable[Any],
    audit_url: str = "",
) -> List[Dict[str, Any]]:
    """Group scenario results under each page URL (Diagnostic table shape)."""
    wanted = [str(u) for u in page_urls if str(u).strip()]
    if not wanted:
        return []

    wanted_set = set(wanted)
    by_url: Dict[str, List[Dict[str, Any]]] = {url: [] for url in wanted}
    counts_by_url: Dict[str, Dict[str, int]] = {
        url: _empty_url_counts() for url in wanted
    }

    for scenario in scenarios or []:
        raw_url = _scenario_source_url(scenario, audit_url)
        if not raw_url:
            continue
        normalized = normalize_audit_url(str(raw_url))
        if normalized not in wanted_set:
            continue
        row = serialize_scenario_result(scenario)
        by_url[normalized].append(row)
        _count_status_into(counts_by_url[normalized], str(row.get("status") or ""))

    results: List[Dict[str, Any]] = []
    for url in wanted:
        counts = counts_by_url[url]
        scenario_rows = by_url[url]
        results.append(
            {
                "url": url,
                "scenario_count": len(scenario_rows),
                "interactions": counts["interactions"],
                "accurate": counts["accurate"],
                "mistracked": counts["mistracked"],
                "dark_data": counts["dark_data"],
                "unutilized": counts["unutilized"],
                "not_present": counts["not_present"],
                "unknown": counts["unknown"],
                "scenarios": scenario_rows,
            }
        )
    return results


def build_website_menu_label_urls(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
    label: str,
    max_pages: Optional[int] = None,
    audit: Any = None,
) -> Optional[Dict[str, Any]]:
    """URL list + per-URL scenario results for one menu label (section or child).

    ``label`` may be a key (``loans``, ``loans/personal-loan``) or display name
    (``Loans``, ``Personal Loan``). Returns ``None`` when no matching label exists.
    """
    scenario_list = _resolve_menu_scenarios(audit, scenarios)
    tree = build_website_menu_tree(
        audit_id=audit_id,
        audit_url=audit_url,
        scenarios=scenario_list,
        include_pages=True,
        max_pages_per_node=None,
    )

    matched: Optional[Dict[str, Any]] = None
    parent_key: Optional[str] = None
    for section in tree["menu"]:
        if _label_matches(section, label):
            matched = section
            break
        for child in section.get("children") or []:
            if isinstance(child, dict) and _label_matches(child, label):
                matched = child
                parent_key = str(section.get("key") or "")
                break
        if matched is not None:
            break

    if matched is None:
        return None

    # Collect pages: leaf pages, or union of child pages for a parent section.
    pages: List[str] = []
    raw_pages = matched.get("pages")
    if isinstance(raw_pages, list) and raw_pages:
        pages = [str(p) for p in raw_pages]
    else:
        seen = set()
        for child in matched.get("children") or []:
            if not isinstance(child, dict):
                continue
            for page in child.get("pages") or []:
                text = str(page)
                if text not in seen:
                    seen.add(text)
                    pages.append(text)
        pages.sort()

    truncated = 0
    if max_pages is not None and max_pages >= 0 and len(pages) > max_pages:
        truncated = len(pages) - max_pages
        pages = pages[:max_pages]

    page_results = build_page_results(
        page_urls=pages,
        scenarios=scenario_list,
        audit_url=audit_url,
    )

    children_out: List[Dict[str, Any]] = []
    for child in matched.get("children") or []:
        if not isinstance(child, dict):
            continue
        child_pages = [str(p) for p in (child.get("pages") or [])]
        child_truncated = 0
        if max_pages is not None and max_pages >= 0 and len(child_pages) > max_pages:
            child_truncated = len(child_pages) - max_pages
            child_pages = child_pages[:max_pages]
        children_out.append(
            {
                "key": child.get("key"),
                "label": child.get("label"),
                "urls": child.get("urls"),
                "interactions": child.get("interactions"),
                "accurate": child.get("accurate"),
                "mistracked": child.get("mistracked"),
                "dark_data": child.get("dark_data"),
                "unutilized": child.get("unutilized"),
                "not_present": child.get("not_present"),
                "state_distribution": child.get("state_distribution"),
                "pages": child_pages,
                "pages_truncated": child_truncated,
                "page_results": build_page_results(
                    page_urls=child_pages,
                    scenarios=scenario_list,
                    audit_url=audit_url,
                ),
            }
        )

    return {
        "audit_id": audit_id,
        "audit_url": tree["audit_url"],
        "home_host": tree["home_host"],
        "key": matched.get("key"),
        "label": matched.get("label"),
        "parent_key": parent_key,
        "subtitle": matched.get("subtitle") or "",
        "urls": matched.get("urls"),
        "interactions": matched.get("interactions"),
        "accurate": matched.get("accurate"),
        "mistracked": matched.get("mistracked"),
        "dark_data": matched.get("dark_data"),
        "unutilized": matched.get("unutilized"),
        "not_present": matched.get("not_present"),
        "unknown": matched.get("unknown"),
        "state_distribution": matched.get("state_distribution"),
        "pages": pages,
        "pages_truncated": truncated,
        "page_results": page_results,
        "children": children_out,
    }
