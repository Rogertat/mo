"""CDP/nodriver breadth-first rendered discovery for Deep Scan (Phase 3 / E3-S3).

Feature-flagged default ON via ``AUDIT_DEEP_CDP_DISCOVERY`` (default ``true``).
Set ``AUDIT_DEEP_CDP_DISCOVERY=false`` to force the legacy HTTP/sitemap crawler.
Actual CDP execution still requires ``AUDIT_BROWSER_ENGINE=nodriver|cdp``.

Uses ``DiscoveryFrontier`` (E3-S2) for queued/leased/visited/failed tracking.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from core.audit.deep_scan.frontier import (
    DiscoveryFrontier,
    FrontierSnapshot,
    clear_memory_frontier,
    create_frontier,
)
from core.audit.deep_scan.link_extractor import (
    extract_js_route_hints,
    extract_links_from_html,
    merge_link_sources,
)
from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY, UrlPolicy


URL_ABOUT_BLANK = "about:blank"

logger = logging.getLogger(__name__)


def cdp_deep_discovery_enabled() -> bool:
    """Feature-flagged default ON — Deep Scan prefers CDP rendered BFS."""
    try:
        from env_defaults import env_audit_deep_cdp_discovery_enabled

        return bool(env_audit_deep_cdp_discovery_enabled())
    except Exception:
        return os.getenv("AUDIT_DEEP_CDP_DISCOVERY", "true").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )


def _discovery_readiness_max_s() -> float:
    """Bounded SPA readiness before BFS link extraction (config-driven)."""
    try:
        from env_defaults import env_audit_discovery_readiness_max_s

        return float(env_audit_discovery_readiness_max_s())
    except Exception:
        return 5.0


def _consent_dismiss_timeout_s() -> float:
    try:
        from env_defaults import env_audit_consent_dismiss_timeout_s

        return float(env_audit_consent_dismiss_timeout_s())
    except Exception:
        return 3.0


def _discovery_budget_s(
    *,
    requested_page_target: Optional[int] = None,
    estimated_pages: Optional[int] = None,
    entry_url: Optional[str] = None,
) -> float:
    """Wall-clock budget for one CDP BFS discovery run (Windows-safe)."""
    try:
        from env_defaults import scaled_deep_cdp_discovery_budget_s

        return float(
            scaled_deep_cdp_discovery_budget_s(
                requested_page_target=requested_page_target,
                estimated_pages=estimated_pages,
                entry_url=entry_url,
            )
        )
    except Exception:
        return 900.0


def _max_pages(*, requested_page_target: Optional[int] = None) -> int:
    from core.audit.depth_limits import effective_discovery_max_pages

    return int(effective_discovery_max_pages(requested_page_target=requested_page_target))


def _stamp_discovery_heartbeat(audit_session_id: Optional[str], *, visited: int, found: int) -> None:
    """Best-effort Redis heartbeat so watchdog can tell slow vs dead discovery."""
    session = str(audit_session_id or "").strip()
    if not session:
        return
    try:
        from core.jobs.audit_task_config import make_redis_client

        client = make_redis_client()
        if client is None:
            return
        key = f"xdr:deep_discovery_hb:{session}"
        payload = f"{int(time.time())}:{int(visited)}:{int(found)}"
        ttl = max(120, int(_discovery_budget_s(entry_url=None)) + 300)
        client.set(key, payload, ex=ttl)
    except Exception as exc:
        logger.debug("discovery heartbeat skipped: %s", exc)


@dataclass
class DiscoveryResult:
    """Declared inventory + frontier dispositions for ledger persistence."""

    urls: List[str] = field(default_factory=list)
    frontier_empty: bool = False
    visited: List[str] = field(default_factory=list)
    failed: Dict[str, str] = field(default_factory=dict)
    excluded: Dict[str, str] = field(default_factory=dict)
    snapshot: Optional[FrontierSnapshot] = None
    inventory_truncated: bool = False
    discovery_max_pages: Optional[int] = None
    deadline_exceeded: bool = False
    discovery_deferred_count: int = 0
    discovery_retried_count: int = 0
    discovery_status: str = "complete"
    discovery_budget_s: Optional[float] = None

    def as_metadata(self) -> Dict[str, Any]:
        meta = {
            "urls_discovered": len(self.urls),
            "bfs_frontier_empty": self.frontier_empty,
            "frontier_empty": self.frontier_empty,
            "visited_count": len(self.visited),
            "failed_count": len(self.failed),
            "excluded_count": len(self.excluded),
            "inventory_truncated": bool(self.inventory_truncated),
            "deadline_exceeded": bool(self.deadline_exceeded),
            "discovery_deferred_count": int(self.discovery_deferred_count),
            "discovery_retried_count": int(self.discovery_retried_count),
            "discovery_status": str(self.discovery_status or "complete"),
        }
        if self.discovery_max_pages is not None:
            meta["discovery_max_pages"] = int(self.discovery_max_pages)
        if self.discovery_budget_s is not None:
            meta["discovery_budget_s"] = float(self.discovery_budget_s)
        return meta


def _min_retry_budget_s() -> float:
    """Minimum remaining wall time required to start a deferred retry wave."""
    raw = (os.getenv("AUDIT_DEEP_DISCOVERY_RETRY_MIN_BUDGET_S") or "").strip()
    try:
        return max(5.0, float(raw)) if raw else 30.0
    except ValueError:
        return 30.0


def _defer_discovery_failure(
    fr: DiscoveryFrontier,
    url: str,
    reason: str,
    *,
    failed_reasons: Dict[str, str],
) -> str:
    """Defer first-pass failure to end-of-queue; terminal-fail on retry wave.

    Returns ``deferred`` or ``failed``.
    """
    detail = str(reason or "failed").strip() or "failed"
    if hasattr(fr, "defer_to_end") and fr.defer_to_end(url, detail):
        failed_reasons[url] = f"deferred:{detail}"
        return "deferred"
    fr.mark_failed(url, detail)
    failed_reasons[url] = detail
    return "failed"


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


async def run_cdp_bfs_discovery(
    entry_url: str,
    *,
    max_pages: Optional[int] = None,
    requested_page_target: Optional[int] = None,
    policy: Optional[UrlPolicy] = None,
    audit_logger: Any = None,
    audit_session_id: Optional[str] = None,
    seed_urls: Optional[Sequence[str]] = None,
    frontier: Optional[DiscoveryFrontier] = None,
    progress_callback: Optional[Any] = None,
    url_batch_callback: Optional[Any] = None,
    deadline_s: Optional[float] = None,
    estimated_pages: Optional[int] = None,
) -> DiscoveryResult:
    """Rendered BFS discovery via nodriver with frontier dispositions."""
    from core.audit.cdp_slice.waits import PageStepTimeout, bind_tab_timeouts
    from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
    from core.browser.nodriver_pool import nodriver_enabled

    url_policy = policy or DEFAULT_URL_POLICY
    seed = url_policy.normalize(entry_url)
    if not seed:
        return DiscoveryResult()
    if not nodriver_enabled():
        if audit_logger is not None:
            audit_logger.warning(
                "CDP Deep discovery requested but nodriver is disabled; skipping"
            )
        return DiscoveryResult(urls=[seed], frontier_empty=True)

    limit = (
        max_pages
        if max_pages is not None
        else _max_pages(requested_page_target=requested_page_target)
    )
    budget_s = (
        float(deadline_s)
        if deadline_s is not None
        else _discovery_budget_s(
            requested_page_target=requested_page_target
            if requested_page_target is not None
            else limit,
            estimated_pages=estimated_pages,
            entry_url=seed,
        )
    )
    budget_s = max(30.0, budget_s)
    deadline_mono = time.monotonic() + budget_s
    session_id = str(audit_session_id or "").strip() or f"cdp-bfs:{seed}"
    owned_frontier = frontier is None
    fr = frontier or create_frontier(session_id)

    initial: List[str] = [seed]
    if seed_urls:
        initial.extend(
            url_policy.filter_urls(list(seed_urls), entry_url=seed, limit=limit)
        )
    fr.enqueue(initial)

    def _offer_discovered_batch() -> None:
        if url_batch_callback is None:
            return
        try:
            url_batch_callback(list(fr.snapshot().discovered or []))
        except Exception as batch_exc:
            logger.debug(
                "CDP BFS url_batch_callback failed session=%s: %s",
                session_id,
                batch_exc,
            )

    _offer_discovered_batch()

    supervisor = CdpBrowserSupervisor()
    lease = await supervisor.checkout()
    tab = None
    failed_reasons: Dict[str, str] = {}
    last_progress_count = 0
    last_progress_mono = 0.0
    deadline_exceeded = False
    discovery_deferred_count = 0
    discovery_retried_count = 0
    retry_wave_started = False
    try:
        if audit_logger is not None:
            try:
                audit_logger.info(
                    f"CDP BFS discovery budget_s={budget_s:.0f} "
                    f"page_cap={limit} entry={seed}"
                )
            except Exception:
                pass
        tab = bind_tab_timeouts(await supervisor.open_tab(lease, URL_ABOUT_BLANK))
        visited = 0

        async def _emit_progress(*, force: bool = False, current_url: str = "") -> None:
            nonlocal last_progress_count, last_progress_mono
            snap = fr.snapshot()
            found = len(snap.discovered) or max(1, visited)
            now = time.monotonic()
            due_time = (now - last_progress_mono) >= 5.0
            due_count = found - last_progress_count >= 3
            if not force and not due_time and not due_count and visited > 0:
                return
            last_progress_mono = now
            last_progress_count = found
            activity = f"Discovering URLs… {found} found ({visited}/{limit} visited)"
            urls_sample = list(snap.discovered[: min(found, 100)]) or [seed]
            _stamp_discovery_heartbeat(
                audit_session_id, visited=visited, found=found
            )
            if audit_logger is not None:
                try:
                    audit_logger.info(
                        activity,
                        data={
                            "phase": "discovery_progress",
                            "found": found,
                            "visited": visited,
                            "limit": limit,
                            "current_url": current_url or None,
                            "budget_remaining_s": max(0.0, deadline_mono - now),
                            "deferred": len(getattr(snap, "deferred", None) or []),
                        },
                        url=current_url or entry_url,
                    )
                except Exception:
                    pass
            if progress_callback is not None:
                try:
                    result = progress_callback(
                        found=found,
                        pages_crawled=visited,
                        activity=activity,
                        urls=urls_sample,
                    )
                    if asyncio.iscoroutine(result):
                        await result
                except Exception as prog_err:
                    logger.debug("CDP discovery progress callback failed: %s", prog_err)
            if audit_session_id:
                try:
                    from core.realtime.websocket_manager import websocket_manager

                    await websocket_manager.send_audit_status_update(
                        audit_session_id,
                        {
                            "status": "RUNNING",
                            "progress_percentage": 0,
                            "current_activity": activity,
                            "url": entry_url,
                            "total_urls": found,
                            "completed_urls": 0,
                            "discovered_urls": found,
                            "pages_crawled": visited,
                        },
                    )
                except Exception as ws_err:
                    logger.debug("CDP discovery progress websocket failed: %s", ws_err)

        await _emit_progress(force=True)

        while visited < limit:
            if fr.is_cancelled():
                break
            if time.monotonic() >= deadline_mono:
                deadline_exceeded = True
                logger.warning(
                    "CDP BFS discovery deadline exceeded session=%s budget_s=%.0f "
                    "visited=%s limit=%s",
                    session_id,
                    budget_s,
                    visited,
                    limit,
                )
                if audit_logger is not None:
                    audit_logger.warning(
                        f"CDP discovery deadline exceeded after {visited} page(s) "
                        f"(budget={budget_s:.0f}s); returning partial inventory"
                    )
                break

            current = fr.lease_next()
            if not current:
                # Primary queue drained — promote deferred URLs once if budget left.
                primary_drained = (
                    fr.primary_empty()
                    if hasattr(fr, "primary_empty")
                    else fr.is_empty()
                )
                remaining = deadline_mono - time.monotonic()
                if (
                    primary_drained
                    and not retry_wave_started
                    and remaining >= _min_retry_budget_s()
                    and hasattr(fr, "promote_deferred")
                ):
                    promoted = list(fr.promote_deferred() or [])
                    if promoted:
                        retry_wave_started = True
                        discovery_retried_count = len(promoted)
                        logger.info(
                            "CDP BFS promoting %s deferred URL(s) for end-of-pass retry "
                            "session=%s remaining_budget_s=%.0f",
                            len(promoted),
                            session_id,
                            remaining,
                        )
                        if audit_logger is not None:
                            audit_logger.info(
                                f"CDP discovery retry wave: {len(promoted)} deferred "
                                f"URL(s) queued (budget_remaining={remaining:.0f}s)"
                            )
                        continue
                break

            visited += 1

            try:
                await tab.get(current)
                supervisor.record_page(lease)
                try:
                    from core.audit.cdp_slice import runtime as cdp_runtime

                    # Wait for SPA/client render before extracting links so
                    # router routes are present (config: AUDIT_DISCOVERY_READINESS_MAX_S).
                    await cdp_runtime.wait_for_page_readiness(
                        tab,
                        max_s=_discovery_readiness_max_s(),
                        fallback_sleep_s=0.8,
                    )
                    await cdp_runtime.apply_consent(
                        tab,
                        dismiss_timeout_s=_consent_dismiss_timeout_s(),
                    )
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
                failed_reasons.pop(current, None)
                _offer_discovered_batch()
                await _emit_progress(current_url=current)
                if supervisor.should_recycle(lease):
                    lease = await supervisor.recycle_if_needed(lease)
                    tab = bind_tab_timeouts(
                        await supervisor.open_tab(lease, URL_ABOUT_BLANK)
                    )
            except PageStepTimeout as nav_timeout:
                logger.warning(
                    "CDP BFS nav timeout on %s: %s — defer/fail and continuing",
                    current,
                    nav_timeout,
                )
                if audit_logger is not None:
                    audit_logger.warning(
                        f"CDP discovery nav timeout: {current}: {nav_timeout}"
                    )
                disposition = _defer_discovery_failure(
                    fr,
                    current,
                    f"nav_timeout:{nav_timeout}",
                    failed_reasons=failed_reasons,
                )
                if disposition == "deferred":
                    discovery_deferred_count += 1
                await _emit_progress(current_url=current)
                continue
            except Exception as page_err:
                logger.warning("CDP BFS failed on %s: %s", current, page_err)
                if audit_logger is not None:
                    audit_logger.warning(
                        f"CDP discovery page failed: {current}: {page_err}"
                    )
                disposition = _defer_discovery_failure(
                    fr,
                    current,
                    str(page_err),
                    failed_reasons=failed_reasons,
                )
                if disposition == "deferred":
                    discovery_deferred_count += 1
                try:
                    lease = await supervisor.recover_from_crash(lease, page_err)
                    tab = bind_tab_timeouts(
                        await supervisor.open_tab(lease, URL_ABOUT_BLANK)
                    )
                except Exception:
                    pass
                await _emit_progress(current_url=current)
                continue

        # Budget hit with deferred left → terminal-fail leftovers (no silent drop).
        if deadline_exceeded and hasattr(fr, "deferred_reasons"):
            leftover = dict(fr.deferred_reasons() or {})
            for url, reason in leftover.items():
                fr.mark_failed(url, reason or "deadline_exceeded_deferred")
                failed_reasons.setdefault(
                    url, str(reason or "deadline_exceeded_deferred")
                )

        snap = fr.snapshot()
        ordered = snap.discovered[:limit] or [seed]
        _offer_discovered_batch()
        await _emit_progress(force=True)
        if audit_logger is not None:
            audit_logger.info(
                f"CDP BFS discovery finished: {len(ordered)} URL(s) from {entry_url} "
                f"(frontier_empty={fr.is_empty()}, deadline_exceeded={deadline_exceeded}, "
                f"deferred={discovery_deferred_count}, retried={discovery_retried_count})"
            )
        failed = dict(failed_reasons)
        for url in snap.failed:
            failed.setdefault(url, "failed")
        # Drop deferred: entries that were only deferred markers after success.
        for url in list(failed.keys()):
            if url in snap.visited:
                failed.pop(url, None)
        frontier_empty = bool(fr.is_empty())
        # Cap or wall-clock hit with work remaining ⇒ incomplete inventory.
        inventory_truncated = bool(deadline_exceeded) or (
            (not frontier_empty) and visited >= limit
        )
        discovery_status = "partial" if inventory_truncated else "complete"
        return DiscoveryResult(
            urls=ordered,
            frontier_empty=frontier_empty,
            visited=list(snap.visited),
            failed=failed,
            excluded={url: "excluded" for url in snap.excluded},
            snapshot=snap,
            inventory_truncated=inventory_truncated,
            discovery_max_pages=limit,
            deadline_exceeded=deadline_exceeded,
            discovery_deferred_count=discovery_deferred_count,
            discovery_retried_count=discovery_retried_count,
            discovery_status=discovery_status,
            discovery_budget_s=budget_s,
        )
    except Exception as exc:
        logger.exception("CDP BFS discovery failed for %s: %s", entry_url, exc)
        if audit_logger is not None:
            audit_logger.warning(f"CDP discovery failed; falling back to entry URL: {exc}")
        return DiscoveryResult(urls=[seed], frontier_empty=False, failed={seed: str(exc)})
    finally:
        if tab is not None:
            await asyncio.gather(tab.close(), return_exceptions=True)
        await supervisor.checkin(lease)
        if owned_frontier:
            clear_memory_frontier(session_id)


async def discover_urls_cdp_bfs(
    entry_url: str,
    *,
    max_pages: Optional[int] = None,
    requested_page_target: Optional[int] = None,
    policy: Optional[UrlPolicy] = None,
    audit_logger: Any = None,
    audit_session_id: Optional[str] = None,
    seed_urls: Optional[Sequence[str]] = None,
    frontier: Optional[DiscoveryFrontier] = None,
    progress_callback: Optional[Any] = None,
) -> list[str]:
    """Rendered BFS discovery via nodriver. Returns normalized eligible URLs.

    On any hard failure, returns ``[normalized_entry]`` so callers can fall back
    without aborting the audit.
    """
    result = await run_cdp_bfs_discovery(
        entry_url,
        max_pages=max_pages,
        requested_page_target=requested_page_target,
        policy=policy,
        audit_logger=audit_logger,
        audit_session_id=audit_session_id,
        seed_urls=seed_urls,
        frontier=frontier,
        progress_callback=progress_callback,
    )
    return list(result.urls)
