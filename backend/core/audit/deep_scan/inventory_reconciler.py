"""Seed reconciliation for Deep Scan (Phase 3 / E3-S4).

Merges entry URL, request inventory seeds, optional sitemap URLs, and rendered
CDP discoveries into one ordered inventory. Seeds *feed* the frontier; they do
not replace rendered discovery.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set

from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY, UrlPolicy


@dataclass
class ReconciliationResult:
    """Merged inventory with per-source counts and orphan candidates."""

    urls: List[str] = field(default_factory=list)
    source_counts: Dict[str, int] = field(default_factory=dict)
    orphan_candidates: List[str] = field(default_factory=list)
    excluded: List[str] = field(default_factory=list)
    bfs_frontier_empty: bool = False

    def as_metadata(self) -> dict:
        return {
            "source_counts": dict(self.source_counts),
            "orphan_candidate_count": len(self.orphan_candidates),
            "excluded_count": len(self.excluded),
            "bfs_frontier_empty": bool(self.bfs_frontier_empty),
            "inventory_url_count": len(self.urls),
        }


async def _discover_sitemap_seed_urls(
    entry_url: str,
    *,
    limit: int,
    audit_logger=None,
) -> List[str]:
    from urllib.parse import urlparse

    from core.audit.crawler import _discover_sitemap_urls

    parsed = urlparse(entry_url)
    return await _discover_sitemap_urls(
        entry_url,
        DEFAULT_URL_POLICY.normalize_host(parsed.hostname or ""),
        limit,
        audit_logger=audit_logger,
    )


def _resolve_sitemap_seed_limit(sitemap_limit: Optional[int]) -> int:
    if sitemap_limit is not None:
        return max(1, int(sitemap_limit))
    try:
        from env_defaults import env_audit_deep_sitemap_seed_limit

        return int(env_audit_deep_sitemap_seed_limit())
    except Exception:
        return 200


async def collect_seed_inventory(
    *,
    entry_url: str,
    project_id: Optional[int] = None,
    inventory_seeds: Optional[Sequence[str]] = None,
    policy: Optional[UrlPolicy] = None,
    sitemap_limit: Optional[int] = None,
    audit_logger=None,
) -> Dict[str, List[str]]:
    """Collect seed sources for reconciliation/frontier seeding."""
    url_policy = policy or DEFAULT_URL_POLICY
    seed = url_policy.normalize(entry_url)
    if not seed:
        return {
            "entry": [],
            "inventory_seeds": [],
            "sitemap": [],
            "historical": [],
        }

    limit = _resolve_sitemap_seed_limit(sitemap_limit)

    sitemap_urls: List[str] = []
    try:
        sitemap_urls = await _discover_sitemap_seed_urls(
            seed,
            limit=limit,
            audit_logger=audit_logger,
        )
    except Exception:
        sitemap_urls = []

    historical_urls: List[str] = []
    if project_id:
        try:
            from sqlmodel import select

            from database import get_db_session
            from models import AnalyticsPresenceAuditDB

            with get_db_session() as session:
                rows = session.exec(
                    select(AnalyticsPresenceAuditDB.url).where(
                        AnalyticsPresenceAuditDB.project_id == int(project_id)
                    )
                ).all()
                historical_urls = [str(row or "").strip() for row in rows if str(row or "").strip()]
        except Exception:
            historical_urls = []

    return {
        "entry": [seed],
        "inventory_seeds": _normalize_list(
            inventory_seeds,
            entry_url=seed,
            policy=url_policy,
            limit=limit,
        ),
        "sitemap": _normalize_list(
            sitemap_urls,
            entry_url=seed,
            policy=url_policy,
            limit=limit,
        ),
        "historical": _normalize_list(
            historical_urls,
            entry_url=seed,
            policy=url_policy,
            limit=limit,
        ),
    }


def _normalize_list(
    urls: Optional[Iterable[str]],
    *,
    entry_url: str,
    policy: UrlPolicy,
    limit: Optional[int] = None,
) -> List[str]:
    if not urls:
        return []
    return policy.filter_urls(list(urls), entry_url=entry_url, limit=limit)


def reconcile_inventory(
    *,
    entry_url: str,
    rendered_urls: Optional[Sequence[str]] = None,
    inventory_seeds: Optional[Sequence[str]] = None,
    sitemap_urls: Optional[Sequence[str]] = None,
    historical_urls: Optional[Sequence[str]] = None,
    policy: Optional[UrlPolicy] = None,
    bfs_frontier_empty: bool = False,
    limit: Optional[int] = None,
) -> ReconciliationResult:
    """Merge seed sources with rendered discovery into a stable URL inventory.

    Orphan candidates = seed/sitemap/historical URLs not seen in rendered BFS.
    """
    url_policy = policy or DEFAULT_URL_POLICY
    seed = url_policy.normalize(entry_url)
    if not seed:
        return ReconciliationResult(bfs_frontier_empty=bfs_frontier_empty)

    entry = [seed]
    seeds = _normalize_list(inventory_seeds, entry_url=seed, policy=url_policy, limit=limit)
    sitemaps = _normalize_list(sitemap_urls, entry_url=seed, policy=url_policy, limit=limit)
    historical = _normalize_list(
        historical_urls, entry_url=seed, policy=url_policy, limit=limit
    )
    rendered = _normalize_list(
        rendered_urls, entry_url=seed, policy=url_policy, limit=limit
    )

    source_counts = {
        "entry": len(entry),
        "inventory_seeds": len(seeds),
        "sitemap": len(sitemaps),
        "historical": len(historical),
        "rendered_cdp": len(rendered),
    }

    rendered_set: Set[str] = set(rendered) if rendered else set()
    # Seeds that never appeared in rendered discovery are orphan candidates.
    seed_union: List[str] = []
    seed_seen: Set[str] = set()
    for group in (entry, seeds, sitemaps, historical):
        for url in group:
            if url in seed_seen:
                continue
            seed_seen.add(url)
            seed_union.append(url)

    orphans = [u for u in seed_union if rendered and u not in rendered_set]

    ordered: List[str] = []
    seen: Set[str] = set()
    # Prefer rendered discovery order, then append missing seeds (orphans).
    for group in (rendered or entry, seed_union):
        for url in group:
            if url in seen:
                continue
            seen.add(url)
            ordered.append(url)
            if limit is not None and len(ordered) >= limit:
                break
        if limit is not None and len(ordered) >= limit:
            break

    return ReconciliationResult(
        urls=ordered,
        source_counts=source_counts,
        orphan_candidates=orphans,
        excluded=[],
        bfs_frontier_empty=bool(bfs_frontier_empty),
    )
