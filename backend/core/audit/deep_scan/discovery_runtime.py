"""Durable Deep Scan URL discovery: CDP Chrome first, sitemap/inventory fallback."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

MODE_CDP_CHROME = "cdp_chrome"
MODE_SITEMAP_FALLBACK = "sitemap_fallback"
MODE_SITEMAP_ONLY = "sitemap_only"
MODE_ENTRY_ONLY = "entry_only"

EXTRACT_HTTP_SITEMAP = "http_sitemap_xml_loc"
EXTRACT_CHROME_BFS = "chrome_bfs_html_links"
EXTRACT_HOW_SITEMAP = (
    "HTTP fetch robots.txt Sitemap: lines and sitemap.xml <urlset>/<loc> "
    "(same-host, no Chrome)"
)
EXTRACT_HOW_CHROME = (
    "Visit each page in Chrome, parse HTML <a href> + JS route hints, "
    "enqueue new URLs"
)
SKIP_FORCE_SITEMAP = "force_sitemap_fallback"
SKIP_CDP_FLAG_OFF = "AUDIT_DEEP_CDP_DISCOVERY=false"
SKIP_NODRIVER_OFF = "nodriver_disabled"


def describe_chrome_bfs_gate(*, force_sitemap_fallback: bool = False) -> Dict[str, Any]:
    """Decide whether Deep Scan URL discovery may use Chrome BFS."""
    from core.audit.deep_scan.cdp_bfs_crawler import cdp_deep_discovery_enabled
    from core.browser.nodriver_pool import nodriver_enabled

    cdp_flag = bool(cdp_deep_discovery_enabled())
    nodriver_on = bool(nodriver_enabled())
    chrome_bfs_on = bool((not force_sitemap_fallback) and cdp_flag and nodriver_on)
    if force_sitemap_fallback:
        skip_reason = SKIP_FORCE_SITEMAP
    elif not cdp_flag:
        skip_reason = SKIP_CDP_FLAG_OFF
    elif not nodriver_on:
        skip_reason = SKIP_NODRIVER_OFF
    else:
        skip_reason = ""
    return {
        "chrome_bfs_on": chrome_bfs_on,
        "cdp_flag": cdp_flag,
        "nodriver_on": nodriver_on,
        "skip_reason": skip_reason,
        "extraction_method": EXTRACT_CHROME_BFS if chrome_bfs_on else EXTRACT_HTTP_SITEMAP,
        "extraction_how": EXTRACT_HOW_CHROME if chrome_bfs_on else EXTRACT_HOW_SITEMAP,
    }


def seed_only_discovery_mode(*, has_seeds: bool, force_sitemap_fallback: bool) -> str:
    """Mode used when Chrome BFS is skipped or unavailable."""
    if has_seeds and force_sitemap_fallback:
        return MODE_SITEMAP_FALLBACK
    if has_seeds:
        return MODE_SITEMAP_ONLY
    return MODE_ENTRY_ONLY


def extraction_log_fields(gate: Dict[str, Any]) -> Dict[str, Any]:
    """Stable crawl-log fields for the chosen URL extraction engine."""
    chrome_on = bool(gate.get("chrome_bfs_on"))
    return {
        "chrome_bfs": "on" if chrome_on else "off",
        "cdp_flag": bool(gate.get("cdp_flag")),
        "nodriver_on": bool(gate.get("nodriver_on")),
        "skip_reason": str(gate.get("skip_reason") or ""),
        "extraction_method": str(gate.get("extraction_method") or EXTRACT_HTTP_SITEMAP),
        "extraction_how": str(gate.get("extraction_how") or EXTRACT_HOW_SITEMAP),
    }


def _platform_label(platforms: Optional[Sequence[str]]) -> str:
    from core.platform.ids import PLATFORM_LAUNCH, resolve_collection_platform_id

    if not platforms:
        logger.warning(
            "discovery_runtime platform missing; defaulting to %s",
            PLATFORM_LAUNCH,
        )
        return PLATFORM_LAUNCH
    return resolve_collection_platform_id(platforms)


def collect_seed_sources_sync(
    *,
    entry_url: str,
    inventory_seeds: Optional[List[str]] = None,
    requested_page_target: Optional[int] = None,
    audit_logger: Any = None,
) -> Dict[str, List[str]]:
    """Sync bridge for seed inventory (HTTP sitemap — no Chromium required)."""
    import asyncio

    from core.audit.deep_scan.inventory_reconciler import collect_seed_inventory

    return asyncio.run(
        collect_seed_inventory(
            entry_url=entry_url,
            inventory_seeds=inventory_seeds,
            requested_page_target=requested_page_target,
            audit_logger=audit_logger,
        )
    )


def run_cdp_bfs_discovery_sync(
    *,
    entry_url: str,
    audit_session_id: str,
    frontier_seeds: Optional[List[str]],
    requested_page_target: Optional[int],
    audit_logger: Any = None,
    deadline_s: Optional[float] = None,
    estimated_pages: Optional[int] = None,
    url_batch_callback: Optional[Any] = None,
) -> Any:
    """Run CDP BFS on a Windows-Proactor-capable loop."""
    from core.audit.deep_scan.cdp_bfs_crawler import run_cdp_bfs_discovery
    from core.audit.page_scan.cdp_runner import run_async_with_browser_loop

    return run_async_with_browser_loop(
        run_cdp_bfs_discovery(
            entry_url,
            audit_session_id=audit_session_id,
            seed_urls=frontier_seeds or None,
            requested_page_target=requested_page_target,
            audit_logger=audit_logger,
            deadline_s=deadline_s,
            estimated_pages=estimated_pages,
            url_batch_callback=url_batch_callback,
        )
    )


def discover_urls_with_chrome_or_fallback(
    *,
    audit_session_id: str,
    entry_url: str,
    inventory_seeds: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
    requested_page_target: Optional[int] = None,
    audit_logger: Any = None,
    force_sitemap_fallback: bool = False,
    url_batch_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """Collect seeds, try CDP Chrome discovery, fall back to sitemap/inventory.

    Works the same for Launch / GTM / AEP — platform is only used for logging.
    When ``url_batch_callback`` is provided, newly discovered URLs are streamed
    to it during CDP BFS (and seed lists are offered for sitemap-only mode).
    """
    from core.audit.deep_scan.durable_crawl_log import log_durable_event
    from core.audit.page_scan.cdp_runner import format_page_collection_error
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    platform = _platform_label(platforms)
    gate = describe_chrome_bfs_gate(
        force_sitemap_fallback=bool(force_sitemap_fallback)
    )
    extract_fields = extraction_log_fields(gate)
    seed_sources = collect_seed_sources_sync(
        entry_url=entry_url,
        inventory_seeds=inventory_seeds,
        requested_page_target=requested_page_target,
        audit_logger=audit_logger,
    )
    sitemap_count = len(seed_sources.get("sitemap") or [])
    inventory_count = len(seed_sources.get("inventory_seeds") or [])
    seed_cap = int(seed_sources.get("seed_cap") or 0)
    estimated_pages = max(sitemap_count, inventory_count, int(seed_cap or 0))
    discovery_budget_s = float(
        scaled_deep_cdp_discovery_budget_s(
            requested_page_target=requested_page_target,
            estimated_pages=estimated_pages or None,
            entry_url=entry_url,
        )
    )
    rendered_urls: List[str] = list(seed_sources.get("entry") or [])
    frontier_empty = True
    discovery_meta: Dict[str, Any] = {}
    discovery_mode = MODE_SITEMAP_ONLY
    fallback_reason = ""

    logger.info(
        "Deep Scan discovery engine chrome_bfs=%s method=%s reason=%s "
        "session=%s platform=%s sitemap_urls=%s how=%s",
        extract_fields["chrome_bfs"],
        extract_fields["extraction_method"],
        extract_fields["skip_reason"] or "chrome_bfs_enabled",
        audit_session_id,
        platform,
        sitemap_count,
        extract_fields["extraction_how"],
    )
    log_durable_event(
        audit_logger,
        f"Deep Scan discovery starting platform={platform} entry={entry_url} "
        f"chrome_bfs={extract_fields['chrome_bfs']} "
        f"method={extract_fields['extraction_method']}: "
        f"{extract_fields['extraction_how']}",
        data={
            "phase": "discovery",
            "platform": platform,
            "entry_url": entry_url,
            "sitemap_urls": sitemap_count,
            "inventory_seeds": inventory_count,
            "seed_cap": seed_cap,
            "sitemap_truncated": bool(seed_sources.get("sitemap_truncated")),
            "force_sitemap_fallback": bool(force_sitemap_fallback),
            "discovery_budget_s": discovery_budget_s,
            "estimated_pages": estimated_pages,
            **extract_fields,
        },
        url=entry_url,
    )

    cdp_on = bool(gate["chrome_bfs_on"])
    if not cdp_on:
        has_seeds = bool(sitemap_count or inventory_count)
        discovery_mode = seed_only_discovery_mode(
            has_seeds=has_seeds,
            force_sitemap_fallback=bool(force_sitemap_fallback),
        )
        fallback_reason = str(gate.get("skip_reason") or "")
        logger.info(
            "discover_urls mode=%s status=used session=%s platform=%s "
            "reason=%s method=%s sitemap_urls=%s inventory_seeds=%s",
            discovery_mode,
            audit_session_id,
            platform,
            fallback_reason,
            extract_fields["extraction_method"],
            sitemap_count,
            inventory_count,
        )
        log_durable_event(
            audit_logger,
            f"discover_urls mode={discovery_mode} reason={fallback_reason} "
            f"method={extract_fields['extraction_method']}: "
            f"{extract_fields['extraction_how']}",
            data={
                "discovery_mode": discovery_mode,
                "platform": platform,
                "sitemap_urls": sitemap_count,
                "inventory_seeds": inventory_count,
                **extract_fields,
            },
            url=entry_url,
        )
    else:
        frontier_seeds: List[str] = []
        for group in ("inventory_seeds", "sitemap", "historical"):
            frontier_seeds.extend(seed_sources.get(group) or [])
        try:
            discovery = run_cdp_bfs_discovery_sync(
                entry_url=entry_url,
                audit_session_id=audit_session_id,
                frontier_seeds=frontier_seeds or None,
                requested_page_target=requested_page_target,
                audit_logger=audit_logger,
                deadline_s=discovery_budget_s,
                estimated_pages=estimated_pages or None,
                url_batch_callback=url_batch_callback,
            )
            rendered_urls = list(discovery.urls or rendered_urls)
            frontier_empty = bool(discovery.frontier_empty)
            discovery_meta = discovery.as_metadata()
            discovery_mode = MODE_CDP_CHROME
            # Wall-clock hit with almost no rendered inventory → prefer sitemap seeds.
            if (
                bool(getattr(discovery, "deadline_exceeded", False))
                and len(rendered_urls) <= 1
                and (sitemap_count or inventory_count)
            ):
                discovery_mode = MODE_SITEMAP_FALLBACK
                fallback_reason = "cdp_discovery_deadline_exceeded"
                frontier_empty = True
                logger.warning(
                    "discover_urls mode=%s status=used session=%s platform=%s "
                    "reason=%s cdp_urls=%s sitemap_urls=%s",
                    discovery_mode,
                    audit_session_id,
                    platform,
                    fallback_reason,
                    len(rendered_urls),
                    sitemap_count,
                )
                log_durable_event(
                    audit_logger,
                    f"discover_urls mode={discovery_mode} reason={fallback_reason}",
                    level="warning",
                    data={
                        "discovery_mode": discovery_mode,
                        "platform": platform,
                        "fallback_reason": fallback_reason,
                        "cdp_url_count": len(rendered_urls),
                        "sitemap_urls": sitemap_count,
                    },
                    url=entry_url,
                )
            else:
                logger.info(
                    "discover_urls mode=%s status=success session=%s platform=%s "
                    "urls=%s sitemap_urls=%s inventory_seeds=%s deadline_exceeded=%s "
                    "method=%s",
                    discovery_mode,
                    audit_session_id,
                    platform,
                    len(rendered_urls),
                    sitemap_count,
                    inventory_count,
                    bool(getattr(discovery, "deadline_exceeded", False)),
                    extract_fields["extraction_method"],
                )
                log_durable_event(
                    audit_logger,
                    f"discover_urls mode={discovery_mode} urls={len(rendered_urls)} "
                    f"deadline_exceeded={bool(getattr(discovery, 'deadline_exceeded', False))} "
                    f"method={extract_fields['extraction_method']}: "
                    f"{extract_fields['extraction_how']}",
                    data={
                        "discovery_mode": discovery_mode,
                        "platform": platform,
                        "url_count": len(rendered_urls),
                        "sitemap_urls": sitemap_count,
                        "inventory_seeds": inventory_count,
                        "deadline_exceeded": bool(
                            getattr(discovery, "deadline_exceeded", False)
                        ),
                        **extract_fields,
                    },
                    url=entry_url,
                )
        except Exception as exc:
            fallback_reason = format_page_collection_error(exc)
            discovery_mode = (
                MODE_SITEMAP_FALLBACK
                if (sitemap_count or inventory_count)
                else MODE_ENTRY_ONLY
            )
            logger.warning(
                "discover_urls mode=%s status=used session=%s platform=%s "
                "reason=%s sitemap_urls=%s inventory_seeds=%s",
                discovery_mode,
                audit_session_id,
                platform,
                fallback_reason,
                sitemap_count,
                inventory_count,
                exc_info=True,
            )
            log_durable_event(
                audit_logger,
                f"discover_urls mode={discovery_mode} fallback reason={fallback_reason} "
                f"method={EXTRACT_HTTP_SITEMAP}: {EXTRACT_HOW_SITEMAP}",
                level="warning",
                data={
                    "discovery_mode": discovery_mode,
                    "platform": platform,
                    "fallback_reason": fallback_reason,
                    "sitemap_urls": sitemap_count,
                    "inventory_seeds": inventory_count,
                    "chrome_bfs": "off",
                    "extraction_method": EXTRACT_HTTP_SITEMAP,
                    "extraction_how": EXTRACT_HOW_SITEMAP,
                },
                url=entry_url,
            )

    discovery_meta = dict(discovery_meta or {})
    discovery_meta["discovery_engine"] = discovery_mode
    discovery_meta["discovery_platform"] = platform
    discovery_meta.update(extract_fields)
    if discovery_mode != MODE_CDP_CHROME:
        discovery_meta["chrome_bfs"] = "off"
        discovery_meta["extraction_method"] = EXTRACT_HTTP_SITEMAP
        discovery_meta["extraction_how"] = EXTRACT_HOW_SITEMAP
    discovery_meta["discovery_budget_s"] = float(
        discovery_meta.get("discovery_budget_s") or discovery_budget_s
    )
    discovery_meta["estimated_pages"] = int(estimated_pages or 0)
    if seed_cap:
        discovery_meta["seed_cap"] = seed_cap
    if seed_sources.get("sitemap_truncated"):
        discovery_meta["sitemap_truncated"] = True
    if fallback_reason:
        discovery_meta["discovery_fallback_reason"] = fallback_reason

    if url_batch_callback is not None:
        seed_offer: List[str] = []
        for group in ("entry", "inventory_seeds", "sitemap", "historical"):
            seed_offer.extend(list(seed_sources.get(group) or []))
        seed_offer.extend(list(rendered_urls or []))
        try:
            url_batch_callback(seed_offer)
        except Exception as batch_exc:
            logger.debug(
                "discover_urls seed batch callback failed session=%s: %s",
                audit_session_id,
                batch_exc,
            )

    return {
        "seed_sources": seed_sources,
        "rendered_urls": rendered_urls,
        "frontier_empty": frontier_empty,
        "discovery_meta": discovery_meta,
        "discovery_mode": discovery_mode,
        "fallback_reason": fallback_reason,
        "platform": platform,
    }
