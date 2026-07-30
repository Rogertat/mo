"""Hook helpers to annotate audits with CDP shadow compare (no user-visible mutation)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from core.browser.cdp_shadow_compare import (
    compare_evidence,
    shadow_mode_enabled,
    summarize_evidence,
)

logger = logging.getLogger(__name__)


def extract_playwright_evidence(audit_data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Best-effort Playwright evidence summary from an audit payload."""
    audit_data = audit_data if isinstance(audit_data, dict) else {}
    td = audit_data.get("technical_details") if isinstance(audit_data.get("technical_details"), dict) else {}
    requests = []
    for key in ("beacons", "network_requests", "captured_requests"):
        raw = td.get(key) or audit_data.get(key)
        if isinstance(raw, list):
            requests.extend(raw)
    scenarios = audit_data.get("scenario_results") or []
    if isinstance(scenarios, list):
        for row in scenarios:
            if not isinstance(row, dict):
                continue
            for ev in row.get("evidence") or []:
                if isinstance(ev, str) and ("http://" in ev or "https://" in ev):
                    requests.append({"url": ev, "body": "", "source": "scenario_evidence"})
    errors = []
    if audit_data.get("error"):
        errors.append(str(audit_data.get("error")))
    return {
        "requests": requests,
        "data_layers": td.get("data_layers") or {},
        "frames": td.get("frames") or [],
        "screenshot": td.get("screenshot"),
        "errors": errors,
        "elapsed_ms": float(td.get("elapsed_ms") or audit_data.get("elapsed_ms") or 0.0),
    }


def annotate_audit_with_shadow(
    audit_data: Dict[str, Any],
    *,
    cdp_evidence: Optional[Dict[str, Any]] = None,
    url: str = "",
) -> Dict[str, Any]:
    """Attach shadow compare summary under technical_details when CDP_SHADOW_MODE is on.

    Never changes health_score, overall_status, or scenario_results.
    """
    if not shadow_mode_enabled():
        return audit_data
    if not isinstance(audit_data, dict):
        return audit_data

    pw_evidence = extract_playwright_evidence(audit_data)
    cdp = cdp_evidence if isinstance(cdp_evidence, dict) else {}
    result = compare_evidence(pw_evidence, cdp)
    logger.info(
        "CDP shadow compare url=%s matched=%s diffs=%s",
        url,
        result.matched,
        len(result.diffs),
    )

    td = dict(audit_data.get("technical_details") or {})
    td["cdp_shadow_compare"] = {
        "enabled": True,
        "matched": result.matched,
        "diff_count": len(result.diffs),
        "diffs": [d.as_dict() for d in result.diffs[:20]],
        "playwright_summary": result.playwright_summary,
        "cdp_summary": result.cdp_summary or summarize_evidence(cdp),
        "elapsed_delta_ms": result.elapsed_delta_ms,
        "user_visible_mutation": False,
    }
    audit_data = dict(audit_data)
    audit_data["technical_details"] = td
    return audit_data


async def collect_cdp_shadow_evidence(url: str) -> Optional[Dict[str, Any]]:
    """Best-effort one-page CDP evidence for shadow mode. Returns None on failure."""
    if not shadow_mode_enabled():
        return None
    try:
        from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
        from core.browser.cdp_collector import CdpEvidenceCollector
        from core.browser.nodriver_pool import nodriver_enabled

        if not nodriver_enabled():
            logger.info("CDP shadow mode on but nodriver disabled; skipping live CDP collect")
            return None

        supervisor = CdpBrowserSupervisor()
        lease = await supervisor.checkout()
        tab = None
        try:
            tab = await supervisor.open_tab(lease, "about:blank")
            collector = CdpEvidenceCollector(page_id=url, scan_type="shadow")
            await collector.attach(tab)
            await tab.get(url)
            bundle = await collector.drain(tab)
            return bundle.as_dict()
        finally:
            if tab is not None:
                import asyncio

                await asyncio.gather(tab.close(), return_exceptions=True)
            await supervisor.checkin(lease)
    except Exception as exc:
        logger.warning("CDP shadow evidence collection failed for %s: %s", url, exc)
        return {"requests": [], "errors": [str(exc)], "elapsed_ms": 0.0}
