"""Shared helpers for building probe scenario rows."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ProbeDiagnostics:
    stage: str
    reason: str
    selector: str = ""
    control_label: str = ""
    retry_count: int = 0
    duration_ms: Optional[float] = None


def log_probe_failure(
    *,
    audit_logger=None,
    stage: str,
    reason: str,
    selector: str = "",
    control_label: str = "",
    retry_count: int = 0,
    duration_ms: Optional[float] = None,
    exc: Optional[BaseException] = None,
) -> ProbeDiagnostics:
    """Structured probe failure logging for audit trails."""
    resolved_reason = reason.strip()
    if not resolved_reason and exc is not None:
        resolved_reason = f"{type(exc).__name__}: {exc}"

    diagnostics = ProbeDiagnostics(
        stage=stage,
        reason=resolved_reason or "unknown",
        selector=selector,
        control_label=control_label,
        retry_count=retry_count,
        duration_ms=duration_ms,
    )
    duration_part = (
        f" duration_ms={int(diagnostics.duration_ms)}"
        if diagnostics.duration_ms is not None
        else ""
    )
    label_part = f' label="{control_label}"' if control_label else ""
    message = (
        f"PROBE FAILED stage={stage} selector={selector or '-'}"
        f"{label_part} reason={diagnostics.reason}"
        f" retry={retry_count}{duration_part}"
    )
    logger.warning(message)
    if audit_logger:
        audit_logger.warning(message)
    return diagnostics


def build_probe_failure_scenario(
    scenario_id: str,
    scenario_title: str,
    diagnostics: ProbeDiagnostics,
    *,
    interaction_kind: Optional[str] = None,
    link_kind: Optional[str] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    if interaction_kind:
        meta["interaction_kind"] = interaction_kind
    if link_kind:
        meta["link_kind"] = link_kind
    if diagnostics.selector:
        meta["selector"] = diagnostics.selector
    if diagnostics.control_label:
        meta["control_label"] = diagnostics.control_label

    return {
        "scenario_id": scenario_id,
        "scenario_title": scenario_title,
        "status": "WARN",
        "category": "Interaction Probe",
        "evidence": [
            f"Stage: {diagnostics.stage}",
            f"Reason: {diagnostics.reason}",
        ],
        "details": (
            f"Probe could not complete for {scenario_title}: "
            f"{diagnostics.reason}"
        ),
        "recommendation": (
            "Review DOM stability and probe selectors for this control"
        ),
        "element_metadata": meta,
        "probe_diagnostics": {
            "stage": diagnostics.stage,
            "reason": diagnostics.reason,
            "selector": diagnostics.selector,
            "control_label": diagnostics.control_label,
            "retry_count": diagnostics.retry_count,
            "duration_ms": diagnostics.duration_ms,
        },
    }


class ProbeTimer:
    """Simple wall-clock timer for probe stages."""

    def __init__(self) -> None:
        self._started = time.perf_counter()

    @property
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self._started) * 1000.0


async def scroll_control_into_view_if_needed(locator, *, timeout: float = 3000) -> None:
    """Scroll only when the control is outside the current viewport."""
    box = await locator.bounding_box()
    if box is not None:
        viewport = locator.page.viewport_size
        if viewport:
            viewport_height = viewport.get("height") or 0
            viewport_width = viewport.get("width") or 0
            in_viewport = (
                box["y"] >= 0
                and box["x"] >= 0
                and box["y"] < viewport_height
                and box["x"] < viewport_width
            )
            if in_viewport:
                return
    await locator.scroll_into_view_if_needed(timeout=timeout)


async def live_click_control_label(control, fallback: str = "") -> str:
    """Human name for a control — mirrors alloy / AEP heal click-name resolution.

    Prefer visible text, then aria-label/title, then img alt, then href leaf. Generic probe
    stubs ("Image link") must not be used for AEP name attribution: alloy names the click
    after alt/aria (e.g. "Xera Bank — Home"), and a stub label false-FAILs Dark Data.
    """
    try:
        live = await control.evaluate(
            """(el) => {
              const clean = (v) => String(v || '').replace(/\\s+/g, ' ').trim();
              let t = clean(el.textContent || el.innerText || '');
              if (!t && el.getAttribute) {
                t = clean(el.getAttribute('aria-label') || el.getAttribute('title') || '');
              }
              if (!t && el.tagName === 'IMG' && el.getAttribute) {
                t = clean(el.getAttribute('alt') || '');
              }
              if (!t && el.querySelector) {
                const img = el.querySelector('img[alt], img[title], img[aria-label]');
                if (img) {
                  t = clean(
                    img.getAttribute('alt')
                    || img.getAttribute('title')
                    || img.getAttribute('aria-label')
                    || ''
                  );
                }
              }
              if (!t && (el.href || (el.getAttribute && el.getAttribute('href')))) {
                try {
                  const href = String(el.href || el.getAttribute('href') || '');
                  const parts = href.split('#')[0].split('?')[0].split('/');
                  t = clean(parts.filter(Boolean).pop() || '');
                } catch (e) {}
              }
              return t;
            }"""
        )
        if str(live or "").strip():
            return str(live).strip()[:120]
    except Exception:
        pass
    return str(fallback or "").strip()[:120]


async def restore_page_if_navigated(page, url_before: str, *, settle_ms: int = 1200) -> bool:
    """Navigate back to ``url_before`` when a probed click left the page.

    Probes that click real links (image links, gallery anchors, menu links) navigate away in
    the common case; without a restore every later candidate's locator is stale and its
    scenario silently drops (Phase-1 finding, fix plan F5 — mirrors the CTA engine's
    ``_restore_page_after_cta_click``). Returns True when a restore navigation happened.
    """
    try:
        if page.url == url_before:
            return False
    except Exception:
        return False
    try:
        await page.goto(url_before, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(settle_ms)
        logger.debug("probe restore: navigated back to %s", url_before)
        return True
    except Exception as exc:
        logger.debug("probe restore to %s failed: %s", url_before, exc)
        return False


def build_probe_scenario(
    scenario_id: str,
    scenario_title: str,
    *,
    interaction_kind: Optional[str] = None,
    link_kind: Optional[str] = None,
    control_label: str = "",
    evidence: Optional[List[str]] = None,
    tracking_count: int = 0,
    status: Optional[str] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    if interaction_kind:
        meta["interaction_kind"] = interaction_kind
    if link_kind:
        meta["link_kind"] = link_kind
    if control_label:
        meta["control_label"] = control_label

    resolved_status = status or ("PASS" if tracking_count > 0 else "FAIL")
    return {
        "scenario_id": scenario_id,
        "scenario_title": scenario_title,
        "status": resolved_status,
        "evidence": list(evidence or []),
        "details": f"Tracking calls after interaction: {tracking_count}",
        "recommendation": (
            "Interaction tracking is firing for this control"
            if resolved_status == "PASS"
            else "Implement analytics tracking for this interaction"
        ),
        "element_metadata": meta,
    }


def subtype_keys_for_scope(
    subtype_keys: frozenset[str],
    scope_runner,
) -> set[str]:
    """Return subtype keys that should run for the current interaction_scope."""
    if not scope_runner or not scope_runner.is_scoped:
        return set(subtype_keys)
    scoped = set(scope_runner.interaction_scope or []) & set(subtype_keys)
    return scoped


async def log_subtype_probe_crawls(
    audit_logger,
    page,
    *,
    subtype_keys: frozenset[str],
    active_subtypes: set[str],
    probed_counts: dict[str, int],
) -> None:
    if not audit_logger:
        return
    from core.interaction.crawl_logging import log_probe_crawl

    page_url = None
    try:
        page_url = page.url
    except Exception:
        pass
    for subtype_key in subtype_keys:
        if subtype_key not in active_subtypes:
            continue
        count = int(probed_counts.get(subtype_key) or 0)
        log_probe_crawl(
            audit_logger,
            url=page_url,
            stage="interaction_probes",
            subtype_key=subtype_key,
            method="dom_locator",
            matched_count=count,
            probed_count=count,
            samples=[],
        )
