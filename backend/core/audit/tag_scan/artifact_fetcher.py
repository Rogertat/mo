"""Fetch discovered Tag Scan artifacts under strict limits."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import List, Optional, Set

import httpx

from core.audit.tag_scan.schemas import (
    DiscoveredArtifact,
    DiscoveryResult,
    FetchedArtifact,
    FetchResult,
)

logger = logging.getLogger(__name__)

USER_AGENT = (
    "TrueMeasure-TagScan/1.0 (+configuration-assessment; not a crawler)"
)
DEFAULT_MAX_ARTIFACTS = 5
DEFAULT_MAX_TOTAL_BYTES = 10 * 1024 * 1024
DEFAULT_TIMEOUT_SEC = 30.0
SKIP_SIGNAL_ONLY_PAGE_URLS = True


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _fetchable_urls(discovery: DiscoveryResult) -> List[DiscoveredArtifact]:
    fetchable: List[DiscoveredArtifact] = []
    for artifact in discovery.artifacts:
        url = (artifact.artifact_url or "").strip()
        if not url:
            continue
        if (
            SKIP_SIGNAL_ONLY_PAGE_URLS
            and artifact.status == "signal_only"
            and url == discovery.source_page_url
        ):
            continue
        if not url.startswith(("http://", "https://")):
            continue
        fetchable.append(artifact)
    return fetchable


async def fetch_discovered_artifacts(
    discovery: DiscoveryResult,
    *,
    max_artifacts: int = DEFAULT_MAX_ARTIFACTS,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    client: Optional[httpx.AsyncClient] = None,
) -> FetchResult:
    """Fetch primary discovered artifacts and record per-URL status."""
    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        )

    warnings: List[str] = []
    fetched: List[FetchedArtifact] = []
    skipped_urls: List[str] = []
    seen_urls: Set[str] = set()
    total_bytes = 0

    candidates = _fetchable_urls(discovery)
    try:
        for artifact in candidates:
            if len(fetched) >= max_artifacts:
                skipped_urls.append(artifact.artifact_url)
                continue
            if artifact.artifact_url in seen_urls:
                continue
            seen_urls.add(artifact.artifact_url)

            if total_bytes >= max_total_bytes:
                skipped_urls.append(artifact.artifact_url)
                warnings.append("Artifact fetch stopped: total byte limit reached")
                continue

            result = await _fetch_one(
                artifact,
                client=client,
                remaining_bytes=max_total_bytes - total_bytes,
            )
            fetched.append(result)
            if result.status == "fetched":
                total_bytes += result.bytes_length
    finally:
        if owns_client:
            await client.aclose()

    return FetchResult(
        artifacts=fetched,
        skipped_urls=skipped_urls,
        limits_applied={
            "max_artifacts": max_artifacts,
            "max_total_bytes": max_total_bytes,
            "artifacts_fetched": len([a for a in fetched if a.status == "fetched"]),
            "total_bytes_fetched": total_bytes,
        },
        warnings=warnings,
    )


async def fetch_additional_artifacts(
    artifacts: List[DiscoveredArtifact],
    existing: FetchResult,
    *,
    max_artifacts: int = DEFAULT_MAX_ARTIFACTS,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    client: Optional[httpx.AsyncClient] = None,
) -> FetchResult:
    """Fetch referenced chunks using remaining count/byte limits; merge into *existing*."""
    if not artifacts:
        return existing

    fetched_count, total_bytes = _existing_fetch_totals(existing)
    remaining_slots = max(0, max_artifacts - fetched_count)
    remaining_bytes = max(0, max_total_bytes - total_bytes)
    seen_urls = _existing_fetch_urls(existing)

    merged_artifacts = list(existing.artifacts)
    skipped_urls = list(existing.skipped_urls)
    warnings = list(existing.warnings)

    if remaining_slots <= 0 or remaining_bytes <= 0:
        for artifact in artifacts:
            url = (artifact.artifact_url or "").strip()
            if url and url not in seen_urls and url not in skipped_urls:
                skipped_urls.append(url)
        if remaining_bytes <= 0:
            warnings.append("Artifact fetch stopped: total byte limit reached")
        return _merged_fetch_result(
            merged_artifacts,
            skipped_urls,
            warnings,
            max_artifacts=max_artifacts,
            max_total_bytes=max_total_bytes,
            total_bytes=total_bytes,
        )

    owns_client = client is None
    http_client = client
    if http_client is None:
        http_client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        )

    added = 0
    try:
        for artifact in artifacts:
            url = (artifact.artifact_url or "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            if added >= remaining_slots:
                skipped_urls.append(url)
                continue
            if total_bytes >= max_total_bytes:
                skipped_urls.append(url)
                warnings.append("Artifact fetch stopped: total byte limit reached")
                continue
            result = await _fetch_one(
                artifact,
                client=http_client,
                remaining_bytes=max_total_bytes - total_bytes,
            )
            merged_artifacts.append(result)
            added += 1
            if result.status == "fetched":
                total_bytes += result.bytes_length
    finally:
        if owns_client:
            await http_client.aclose()

    return _merged_fetch_result(
        merged_artifacts,
        skipped_urls,
        warnings,
        max_artifacts=max_artifacts,
        max_total_bytes=max_total_bytes,
        total_bytes=total_bytes,
    )


def _existing_fetch_totals(existing: FetchResult) -> tuple[int, int]:
    limits = existing.limits_applied or {}
    fetched = [item for item in existing.artifacts if item.status == "fetched"]
    count = len(existing.artifacts)
    stored_bytes = limits.get("total_bytes_fetched")
    if stored_bytes is None:
        total_bytes = sum(item.bytes_length for item in fetched)
    else:
        total_bytes = int(stored_bytes)
    return count, total_bytes


def _existing_fetch_urls(existing: FetchResult) -> Set[str]:
    urls: Set[str] = set()
    for artifact in existing.artifacts:
        if artifact.url:
            urls.add(artifact.url)
    for skipped in existing.skipped_urls:
        if skipped:
            urls.add(skipped)
    return urls


def _merged_fetch_result(
    artifacts: List[FetchedArtifact],
    skipped_urls: List[str],
    warnings: List[str],
    *,
    max_artifacts: int,
    max_total_bytes: int,
    total_bytes: int,
) -> FetchResult:
    fetched_ok = [item for item in artifacts if item.status == "fetched"]
    return FetchResult(
        artifacts=artifacts,
        skipped_urls=skipped_urls,
        limits_applied={
            "max_artifacts": max_artifacts,
            "max_total_bytes": max_total_bytes,
            "artifacts_fetched": len(fetched_ok),
            "total_bytes_fetched": total_bytes,
        },
        warnings=_dedupe_preserve(warnings),
    )


def _dedupe_preserve(values: List[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


async def _fetch_one(
    artifact: DiscoveredArtifact,
    *,
    client: httpx.AsyncClient,
    remaining_bytes: int,
) -> FetchedArtifact:
    url = artifact.artifact_url
    try:
        response = await client.get(url)
        status_code = response.status_code
        if status_code in {401, 403}:
            return FetchedArtifact(
                url=url,
                status="auth_required",
                http_status=status_code,
                error=f"HTTP {status_code} fetching artifact",
                platform=artifact.platform,
                fetched_at=_utc_now(),
            )
        response.raise_for_status()
        raw = response.content
        if len(raw) > remaining_bytes:
            return FetchedArtifact(
                url=url,
                status="skipped",
                http_status=status_code,
                bytes_length=len(raw),
                error="Artifact exceeds remaining byte budget",
                platform=artifact.platform,
                fetched_at=_utc_now(),
            )
        charset = response.encoding or "utf-8"
        try:
            body_text = raw.decode(charset, errors="replace")
        except LookupError:
            body_text = raw.decode("utf-8", errors="replace")
        return FetchedArtifact(
            url=str(response.url),
            status="fetched",
            http_status=status_code,
            content_type=str(response.headers.get("Content-Type") or ""),
            sha256=hashlib.sha256(raw).hexdigest(),
            bytes_length=len(raw),
            fetched_at=_utc_now(),
            platform=artifact.platform,
            body=body_text,
        )
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        status = "missing" if code == 404 else "inaccessible"
        return FetchedArtifact(
            url=url,
            status=status,
            http_status=code,
            error=f"HTTP {code} fetching artifact",
            platform=artifact.platform,
            fetched_at=_utc_now(),
        )
    except httpx.RequestError as exc:
        logger.debug("Tag Scan artifact fetch failed for %s: %s", url, exc)
        return FetchedArtifact(
            url=url,
            status="inaccessible",
            error=str(exc),
            platform=artifact.platform,
            fetched_at=_utc_now(),
        )
