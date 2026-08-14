"""Navigation interaction probes (menu, hamburger, breadcrumb, pagination, sidebar, anchor)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner, scope_includes_key
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    restore_page_if_navigated,
    scroll_control_into_view_if_needed,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

NAVIGATION_SUBTYPE_KEYS = frozenset(
    {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "menu_navigation": (
        "nav:not([role='banner']) a[href], "
        "[role='navigation']:not([aria-label*='breadcrumb' i]) a[href]"
    ),
    "hamburger_menu": (
        "[aria-label*='menu' i], [aria-label*='toggle' i], "
        ".hamburger, .hamburger-menu, button[class*='hamburger' i], "
        "[class*='hamburger'], [data-menu-toggle], .navbar-toggler, "
        "button[aria-expanded][aria-controls]"
    ),
    "breadcrumb_navigation": (
        "[aria-label='breadcrumb'] a[href], .breadcrumb a[href], "
        "ol.breadcrumb a[href], nav[aria-label*='breadcrumb' i] a[href]"
    ),
    "pagination": (
        "a[aria-label*='next' i], a[aria-label*='previous' i], "
        "[role='navigation'][aria-label*='pagin' i] a[href], "
        ".pagination a[href], .page-link, button[aria-label='Next'], "
        "button[aria-label='Previous']"
    ),
    "sidebar_navigation": (
        "aside a[href], [role='complementary'] a[href], .sidebar-nav a[href], "
        ".sidebar a[href]"
    ),
    "anchor_link_navigation": "a[href^='#']",
}

_SCENARIO_IDS = {
    "menu_navigation": "menu_navigation_tracking",
    "hamburger_menu": "hamburger_menu_tracking",
    "breadcrumb_navigation": "breadcrumb_navigation_tracking",
    "pagination": "pagination_tracking",
    "sidebar_navigation": "sidebar_navigation_tracking",
    "anchor_link_navigation": "anchor_link_navigation_tracking",
}

_BACK_TO_TOP_HREF_TOKENS = frozenset(
    {
        "#top",
        "#page-top",
        "#back-to-top",
        "#scroll-top",
        "#gototop",
        "#to-top",
    }
)


def navigation_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    """Return navigation subtype keys that should run for the current scope."""
    if not scope_runner or not scope_runner.is_scoped:
        return set(NAVIGATION_SUBTYPE_KEYS)
    scoped = set(scope_runner.interaction_scope or []) & NAVIGATION_SUBTYPE_KEYS
    return scoped


def is_navigable_href(href: Optional[str]) -> bool:
    """Return True when href is safe to click for navigation auditing."""
    value = str(href or "").strip()
    if not value or value == "#":
        return False
    lowered = value.lower()
    if lowered.startswith(("tel:", "mailto:", "javascript:")):
        return False
    return True


def is_valid_anchor_href(href: Optional[str]) -> bool:
    """Return True for in-page anchor links (excludes back-to-top and SPA hash routes)."""
    value = str(href or "").strip()
    if not value.startswith("#"):
        return False
    if value in ("#", "#!"):
        return False
    if value.startswith("#/"):
        return False
    if value.lower() in _BACK_TO_TOP_HREF_TOKENS:
        return False
    if any(token in value.lower() for token in ("back-to-top", "scroll-top", "gototop")):
        return False
    return True


async def _probe_control(
    page,
    *,
    control,
    subtype_key: str,
    label: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    interact,
    extra_evidence: Optional[List[str]] = None,
) -> Dict[str, Any]:
    evidence = [f"Control: {label}", f"Subtype: {subtype_key}", f"Selector: {selector}"]
    if extra_evidence:
        evidence.extend(extra_evidence)

    return await evaluate_probe_interaction(
        page,
        interact,
        scenario_id=_SCENARIO_IDS.get(subtype_key, "navigation_tracking"),
        scenario_title=f"{subtype_key.replace('_', ' ').title()} Tracking",
        interaction_filter_key=subtype_key,
        element={"text": label, "control_label": label},
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        interaction_kind=subtype_key,
        control_label=label,
        evidence_lines=evidence,
        audit_logger=audit_logger,
        log_label=label,
    )


async def _run_link_subtype(
    page,
    *,
    subtype_key: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    href_filter,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        url_before = page.url
        try:
            if not await control.is_visible():
                continue
            href = await control.get_attribute("href")
            if not href_filter(href):
                continue
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or href or subtype_key

            async def _click(target=control, before_url=url_before) -> None:
                await scroll_control_into_view_if_needed(target, timeout=3000)
                await target.click(timeout=3000)
                try:
                    await page.wait_for_timeout(500)
                except Exception:
                    pass

            extra = [f"href: {href}", f"URL before: {url_before}"]
            try:
                extra.append(f"URL after: {page.url}")
            except Exception:
                pass

            scenarios.append(
                await _probe_control(
                    page,
                    control=control,
                    subtype_key=subtype_key,
                    label=control_label,
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=_click,
                    extra_evidence=extra,
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Navigation probe failed for %s index %s: %s", subtype_key, index, exc)
            continue
        finally:
            # menu/breadcrumb/pagination links navigate by design — restore so the remaining
            # candidates stay probeable (fix plan F5; Phase-1 finding: no navigate-back)
            await restore_page_if_navigated(page, url_before)

    return scenarios


async def _run_hamburger_subtype(
    page,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    selector = _SUBTYPE_SELECTORS["hamburger_menu"]
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = aria or label or "Hamburger menu"
            expanded_before = await control.get_attribute("aria-expanded")

            async def _toggle(target=control) -> None:
                await scroll_control_into_view_if_needed(target, timeout=3000)
                await target.click(timeout=3000)
                try:
                    await page.wait_for_timeout(400)
                except Exception:
                    pass

            scenarios.append(
                await _probe_control(
                    page,
                    control=control,
                    subtype_key="hamburger_menu",
                    label=control_label,
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=_toggle,
                    extra_evidence=[f"aria-expanded before: {expanded_before or 'n/a'}"],
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Hamburger menu probe failed at index %s: %s", index, exc)
            continue

    return scenarios


async def _run_anchor_subtype(
    page,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    selector = _SUBTYPE_SELECTORS["anchor_link_navigation"]
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0
    scroll_before = 0

    try:
        scroll_before = await page.evaluate("() => window.scrollY || 0")
    except Exception:
        pass

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            href = await control.get_attribute("href")
            if not is_valid_anchor_href(href):
                continue
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or href or "Anchor link"

            async def _click_anchor(target=control) -> None:
                await scroll_control_into_view_if_needed(target, timeout=3000)
                await target.click(timeout=3000)
                try:
                    await page.wait_for_timeout(400)
                except Exception:
                    pass

            scenarios.append(
                await _probe_control(
                    page,
                    control=control,
                    subtype_key="anchor_link_navigation",
                    label=control_label,
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=_click_anchor,
                    extra_evidence=[
                        f"href: {href}",
                        f"scrollY before: {scroll_before}",
                    ],
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Anchor link probe failed at index %s: %s", index, exc)
            continue

    return scenarios


async def run_navigation_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Run navigation subtype probes gated by interaction_scope."""
    if page is None:
        return []

    subtypes = navigation_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in NAVIGATION_SUBTYPE_KEYS}

    if "menu_navigation" in subtypes:
        rows = await _run_link_subtype(
            page,
            subtype_key="menu_navigation",
            selector=_SUBTYPE_SELECTORS["menu_navigation"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            href_filter=is_navigable_href,
        )
        scenarios.extend(rows)
        probed_counts["menu_navigation"] = len(rows)

    if "hamburger_menu" in subtypes:
        rows = await _run_hamburger_subtype(
            page,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        )
        scenarios.extend(rows)
        probed_counts["hamburger_menu"] = len(rows)

    if "breadcrumb_navigation" in subtypes:
        rows = await _run_link_subtype(
            page,
            subtype_key="breadcrumb_navigation",
            selector=_SUBTYPE_SELECTORS["breadcrumb_navigation"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            href_filter=is_navigable_href,
        )
        scenarios.extend(rows)
        probed_counts["breadcrumb_navigation"] = len(rows)

    if "pagination" in subtypes:
        rows = await _run_link_subtype(
            page,
            subtype_key="pagination",
            selector=_SUBTYPE_SELECTORS["pagination"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            href_filter=is_navigable_href,
        )
        scenarios.extend(rows)
        probed_counts["pagination"] = len(rows)

    if "sidebar_navigation" in subtypes:
        rows = await _run_link_subtype(
            page,
            subtype_key="sidebar_navigation",
            selector=_SUBTYPE_SELECTORS["sidebar_navigation"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            href_filter=is_navigable_href,
        )
        scenarios.extend(rows)
        probed_counts["sidebar_navigation"] = len(rows)

    if "anchor_link_navigation" in subtypes:
        rows = await _run_anchor_subtype(
            page,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        )
        scenarios.extend(rows)
        probed_counts["anchor_link_navigation"] = len(rows)

    if audit_logger:
        from core.interaction.crawl_logging import log_probe_crawl

        page_url = None
        try:
            page_url = page.url
        except Exception:
            pass
        for subtype_key, count in probed_counts.items():
            if subtype_key not in subtypes:
                continue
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

    if scope_runner and scope_runner.is_scoped:
        for subtype_key in sorted(subtypes):
            if scope_includes_key(scope_runner, subtype_key):
                scope_runner.record_run(subtype_key)

    return scenarios
