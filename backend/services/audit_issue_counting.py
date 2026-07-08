"""
Aligns persisted total_issues_found with the Audit UI (audit-results-real.tsx):
one "issue" = one failing *category* per URL (worst status per category), not raw scenario rows.

Also mirrors mapScenarioToCategory from the frontend for consistent grouping.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional


def normalize_audit_url(raw: Optional[str]) -> str:
    """
    Same normalization as ComprehensiveAuditService._normalize_url so URL keys match
    requested_urls and scenario source_url values.
    """
    from urllib.parse import urlsplit, urlunsplit

    from services.url_protocol import canonical_audit_scheme, ensure_url_with_protocol, is_localhost_host

    if raw is None:
        return "/"
    url = ensure_url_with_protocol(raw.strip())
    if url.startswith("http://") and not is_localhost_host(url):
        url = url.replace("http://", "https://", 1)

    parts = urlsplit(url)
    scheme = canonical_audit_scheme(url)
    netloc = parts.netloc.lower()
    if netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif netloc.endswith(":443"):
        netloc = netloc[:-4]
    if netloc.startswith("www."):
        netloc = netloc[4:]

    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    if not path:
        path = "/"

    return urlunsplit((scheme, netloc, path, "", ""))


def map_scenario_to_category(scenario_title: str, scenario_id: str) -> str:
    """
    Port of mapScenarioToCategory in frontend components/audit-results-real.tsx
    (order of branches must match).
    """
    title = (scenario_title or "").lower()
    sid = (scenario_id or "").lower()

    if (
        "search keyword" in title
        or "search result" in title
        or "searches with result" in title
        or "searches without result" in title
        or "internal search" in title
        or ("search" in title and "tracking" in title)
        or "search" in sid
    ):
        return "Internal Search Audit"

    if (
        "button click" in title
        or "click tracking" in title
        or "link tracking parameters" in title
        or "interaction" in title
        or "cta_" in sid
        or "aep_cta" in sid
        or "button_" in sid
        or "click_" in sid
        # AEP shared/Web SDK interaction ids that carry no click_/button_ token
        or "hover" in sid
        or "dropdown" in sid
        or "location" in sid
        or "commerce" in sid
        or (
            "button" in title
            and ("success" in title or "failure" in title or "tracking" in title)
        )
        or ("link" in title and "tracking" in title)
    ):
        return "Interaction Tracking Audit"

    if (
        "404" in title
        or "error page" in title
        or "404" in sid
        or "error page tagging" in title
    ):
        return "Error Detection"

    if (
        "form" in title
        or "form" in sid
        or "form load" in title
        or "form_load" in sid
        or "form error" in title
        or "form_error" in sid
        or "form drop" in title
        or "abandon" in title
        or "form_drop" in sid
        or "form complete" in title
        or "form_complete" in sid
        or "form interaction" in title
        or "form_interaction" in sid
        or "scroll" in title
        or "scroll" in sid
        or "scroll depth" in title
    ):
        return "Form & Engagement Tracking Audit"

    if (
        "multiple server" in title
        or "multiple_server" in sid
        or "multiple report suite" in title
        or "multiple_report_suite" in sid
        or ("report suite" in title and "multiple" in title)
        or "duplicate_events" in sid
        or "duplicate event" in title
        or "multiple_datastream" in sid
        or "multiple datastream" in title
        or "excessive_firing" in sid
        or "excessive firing" in title
    ):
        return "Tag Firing Behavior"

    if (
        "dtm" in title
        or "dtm" in sid
        or "rsid" in title
        or "rsid" in sid
        or "pagename" in title
        or "page name" in title
        or "pagename" in sid
        # AEP config/datastream/org validation (the Web SDK analog of rsid/pagename validation)
        or "config_id" in sid
        or "org_id" in sid
        or "datastream_config" in sid
    ):
        return "Library Validation"

    if (
        "analytics code" in title
        or "appmeasurement" in title
        or "launch" in title
        or "beacon" in title
        or "javascript" in title
        or "analytics" in sid
    ):
        return "Tag Presence Audit"

    if (
        "tracking_stability" in sid
        or "tracking stability" in title
        or "stability" in sid
        or "stability" in title
    ):
        return "Tracking Stability Audit"

    return "Tag Presence Audit"


# Mirror audit-results-real.tsx statusPriority EXACTLY: ORPHAN > FAIL > WARN > PASS.
# INFO / unknown are absent from the table -> priority 0 (below the PASS seed), so they can
# never become the "worst" status of a category. This matches the frontend urlGroups reducer
# `reduce((acc,s)=> (prio[s]??0) > (prio[acc]??0) ? s : acc, 'PASS')` used to decide the issue
# list (failingCategories = categories.filter(c => c.groupStatus !== 'PASS')).
_STATUS_PRIORITY = {"ORPHAN": 4, "FAIL": 3, "WARN": 2, "PASS": 1}


def _worst_status(statuses: List[str]) -> str:
    # Seed at "PASS" and only replace on a STRICTLY-greater priority, exactly like the frontend
    # reducer. This is why an INFO-only (or unknown-only) category resolves to "PASS" (priority 0
    # never beats the PASS seed) and is therefore NOT counted as an issue, while an ORPHAN row
    # (priority 4) wins and IS counted.
    worst = "PASS"
    for s in statuses:
        if _STATUS_PRIORITY.get(s, 0) > _STATUS_PRIORITY.get(worst, 0):
            worst = s
    return worst


def _failing_category_count_for_scenarios(scenarios: List[Dict[str, Any]]) -> int:
    by_cat: Dict[str, List[str]] = defaultdict(list)
    for s in scenarios:
        cat = map_scenario_to_category(
            str(s.get("scenario_title") or ""),
            str(s.get("scenario_id") or ""),
        )
        st = str(s.get("status") or "UNKNOWN")
        by_cat[cat].append(st)

    n = 0
    for statuses in by_cat.values():
        # An "issue" = a category whose worst status is not PASS, matching the frontend's
        # `failingCategories = categories.filter(c => c.groupStatus !== 'PASS')`. Because
        # _worst_status seeds at PASS and INFO/unknown have priority 0, an INFO-only category
        # (e.g. "Internal Search Audit" on a site with no search box, or "Form & Engagement"
        # when no form/commerce fires) resolves to PASS and is correctly NOT counted — fixing
        # the prior over-count — while ORPHAN/FAIL/WARN categories are counted as before.
        if _worst_status(statuses) != "PASS":
            n += 1
    return n


def count_ui_aligned_total_issues(
    scenario_results: List[Dict[str, Any]],
    *,
    audit_root_url: str,
    requested_urls: List[str],
    failed_url_details: Optional[List[Dict[str, Any]]] = None,
) -> int:
    """
    Count failing *categories* per URL (same as urlGroups / countTotalIssues in the UI).

    - Groups scenarios by normalized source_url (falls back to audit_root_url).
    - Seeds all requested URLs so empty pages are included (matching frontend byUrl seeding).
    - Appends +1 issue per failed_url entry whose normalized URL is not already present in
      the URL set derived from requested_urls + scenarios (mirrors optional Analysis row).
    """
    root = normalize_audit_url(audit_root_url)

    by_url: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for raw in requested_urls or []:
        nu = normalize_audit_url(raw)
        if nu and nu != "/":
            if nu not in by_url:
                by_url[nu] = []

    for s in scenario_results or []:
        su = (s.get("source_url") or "").strip()
        page_url = normalize_audit_url(su) if su else root
        if page_url == "/":
            page_url = root
        if page_url not in by_url:
            by_url[page_url] = []
        by_url[page_url].append(s)

    total = 0
    group_urls = set(by_url.keys())

    for _, scenarios in by_url.items():
        total += _failing_category_count_for_scenarios(scenarios)

    if failed_url_details:
        for failed in failed_url_details:
            if not isinstance(failed, dict):
                continue
            raw_failed = (failed.get("url") or "").strip()
            if not raw_failed:
                continue
            nf = normalize_audit_url(raw_failed)
            if nf and nf not in group_urls:
                total += 1

    return total
