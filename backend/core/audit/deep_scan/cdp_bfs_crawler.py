"""CDP/nodriver breadth-first rendered discovery for Deep Scan (Phase 3 / E3-S3).

Default is OFF. Enable with ``AUDIT_DEEP_CDP_DISCOVERY=1`` (and nodriver engine).
When disabled, Deep Scan keeps the existing HTTP/sitemap crawler path.

Uses ``DiscoveryFrontier`` (E3-S2) for queued/leased/visited/failed tracking.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, List, Optional, Sequence

from core.audit.deep_scan.frontier import (
    DiscoveryFrontier,
    clear_memory_frontier,
    create_frontier,
)
from core.audit.deep_scan.link_extractor import (
    extract_js_route_hints,
    extract_links_from_html,
    merge_link_sources,
)
from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY, UrlPolicy

logger = logging.getLogger(__name__)


def cdp_deep_discovery_enabled() -> bool:
    """Feature flag — safe default leaves legacy crawler in place."""
    return os.getenv("AUDIT_DEEP_CDP_DISCOVERY", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _max_pages() -> int:
    raw = os.getenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "200").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 200


async def _page_html(tab: Any) -> str:
    try:
        raw = await tab.evaluate("document.documentElement.outerHTML")
        if isinstance(raw, str):
            return raw
        if isinstance(raw, dict) and "value" in raw:
            return str(raw.get("value") or "")
        return str(raw or "")
    except Exception:
        return ""


async def discover_urls_cdp_bfs(
    entry_url: str,
    *,
    max_pages: Optional[int] = None,
    policy: Optional[UrlPolicy] = None,
    audit_logger: Any = None,
    audit_session_id: Optional[str] = None,
    seed_urls: Optional[Sequence[str]] = None,
    frontier: Optional[DiscoveryFrontier] = None,
) -> list[str]:
    """Rendered BFS discovery via nodriver. Returns normalized eligible URLs.

    On any hard failure, returns ``[normalized_entry]`` so callers can fall back
    without aborting the audit.
    """
    from core.browser.nodriver_pool import NodriverBrowserPool, nodriver_enabled

    url_policy = policy or DEFAULT_URL_POLICY
    seed = url_policy.normalize(entry_url)
    if not seed:
        return []
    if not nodriver_enabled():
        if audit_logger is not None:
            audit_logger.warning(
                "CDP Deep discovery requested but nodriver is disabled; skipping"
            )
        return [seed]

    limit = max_pages if max_pages is not None else _max_pages()
    session_id = str(audit_session_id or "").strip() or f"cdp-bfs:{seed}"
    owned_frontier = frontier is None
    fr = frontier or create_frontier(session_id)

    initial: List[str] = [seed]
    if seed_urls:
        initial.extend(
            url_policy.filter_urls(list(seed_urls), entry_url=seed, limit=limit)
        )
    fr.enqueue(initial)

    pool = NodriverBrowserPool.get()
    lease = await pool.checkout()
    tab = None
    try:
        browser = lease.browser
        tab = await browser.get("about:blank", new_tab=True)
        visited = 0
        while visited < limit:
            if fr.is_cancelled():
                break
            current = fr.lease_next()
            if not current:
                break
            visited += 1
            try:
                await tab.get(current)
                await asyncio.sleep(0.8)
                try:
                    from core.audit.cdp_slice import runtime as cdp_runtime

                    await cdp_runtime.apply_consent(tab)
                    await cdp_runtime.bounded_scroll(tab, steps=2)
                except Exception:
                    pass
                html = await _page_html(tab)
                raw_links = merge_link_sources(
                    extract_links_from_html(html, base_url=current),
                    extract_js_route_hints(html, base_url=current),
                )
                eligible = url_policy.filter_urls(
                    raw_links, entry_url=seed, limit=limit
                )
                fr.enqueue(eligible)
                fr.mark_visited(current)
            except Exception as page_err:
                logger.warning("CDP BFS failed on %s: %s", current, page_err)
                if audit_logger is not None:
                    audit_logger.warning(
                        f"CDP discovery page failed: {current}: {page_err}"
                    )
                fr.mark_failed(current, str(page_err))
                continue

        snap = fr.snapshot()
        ordered = snap.discovered[:limit] or [seed]
        if audit_logger is not None:
            audit_logger.info(
                f"CDP BFS discovery finished: {len(ordered)} URL(s) from {entry_url} "
                f"(frontier_empty={fr.is_empty()})"
            )
        return ordered
    except Exception as exc:
        logger.exception("CDP BFS discovery failed for %s: %s", entry_url, exc)
        if audit_logger is not None:
            audit_logger.warning(f"CDP discovery failed; falling back to entry URL: {exc}")
        return [seed]
    finally:
        if tab is not None:
            await asyncio.gather(tab.close(), return_exceptions=True)
        await pool.checkin(lease)
        if owned_frontier:
            clear_memory_frontier(session_id)
