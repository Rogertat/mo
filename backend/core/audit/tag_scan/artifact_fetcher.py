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
