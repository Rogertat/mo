import asyncio
from collections import deque
import gzip
import json
import logging
import os
import re
import sys
import tempfile
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET
import aiohttp
from bs4 import BeautifulSoup
from core.audit.deep_scan.link_extractor import extract_links_from_html


def _dir_is_writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        return os.access(path, os.W_OK)
    except OSError:
        return False


def ensure_crawl4ai_writable_base() -> str:
    """Point crawl4ai at a directory it can mkdir ``.crawl4ai`` under.

    crawl4ai 0.9.x runs ``os.makedirs({CRAWL4_AI_BASE_DIRECTORY or Path.home()}/.crawl4ai)``
    at import time. Jenkins pytest uses ``docker run --user 115:120`` with HOME=/,
    which raises ``PermissionError: '/.crawl4ai'`` and aborts collection.
    """
    candidates = [
        os.environ.get("CRAWL4_AI_BASE_DIRECTORY") or "",
        os.environ.get("HOME") or "",
        os.path.join(os.getcwd(), ".crawl4ai-home"),
        tempfile.gettempdir(),
        "/tmp",
    ]
    for root in candidates:
        root = (root or "").strip()
        if not root or root == "/":
            continue
        if _dir_is_writable(os.path.join(root, ".crawl4ai")):
            os.environ["CRAWL4_AI_BASE_DIRECTORY"] = root
            return root
    fallback = tempfile.mkdtemp(prefix="crawl4ai-")
    os.environ["CRAWL4_AI_BASE_DIRECTORY"] = fallback
    return fallback


ensure_crawl4ai_writable_base()
try:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    from crawl4ai.extraction_strategy import NoExtractionStrategy
    CRAWL4AI_AVAILABLE = True
    CRAWL4AI_IMPORT_ERROR = ""
except (ImportError, OSError) as import_error:
    # Keep crawler importable when crawl4ai is missing or cannot write its cache dir.
    AsyncWebCrawler = None
    BrowserConfig = None
    CacheMode = None
    CrawlerRunConfig = None
    NoExtractionStrategy = None
    CRAWL4AI_AVAILABLE = False
    CRAWL4AI_IMPORT_ERROR = str(import_error)

USER_AGENT_CHROME_WIN = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

logger = logging.getLogger(__name__)

ProgressCallback = Callable[..., Awaitable[None]]


class CrawlResult(list):
    """URL list plus discovery truncation / cancel metadata (Phase 11)."""

    def __init__(
        self,
        urls: Optional[List[str]] = None,
        *,
        discovery_truncated: bool = False,
        cancelled: bool = False,
    ):
        super().__init__(urls or [])
        self.discovery_truncated = bool(discovery_truncated)
        self.cancelled = bool(cancelled)


def _discovery_budget_s(explicit: Optional[float] = None) -> float:
    if explicit is not None:
        return max(1.0, float(explicit))
    try:
        from env_defaults import env_audit_discovery_budget_s

        return float(env_audit_discovery_budget_s())
    except Exception:
        return 900.0


def normalize_host(host: str) -> str:
    """Normalize host so 'www.domain.com' and 'domain.com' are treated the same."""
    host = host.strip().lower()
    if host.startswith("www."):
        return host[4:]
    return host


def normalize_url(url):
    """
    Normalize URL by removing trailing slash and ensuring consistent format.
    
    Args:
        url: The URL to normalize
        
    Returns:
        Normalized URL
    """
    # Parse the URL
    parsed = urlparse(url)
    netloc = (parsed.netloc or "").lower()
    if parsed.scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif parsed.scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]
    path = parsed.path
    
    # Always remove trailing slash to normalize URLs
    # This makes https://example.com and https://example.com/ the same
    if path.endswith('/') and len(path) > 1:
        path = path.rstrip('/')
    
    # Rebuild URL
    normalized = f"{parsed.scheme.lower()}://{netloc}{path}"
    if parsed.query:
        normalized += f"?{parsed.query}"
    
    return normalized

def remove_tracking_params(url):
    """
    Remove common tracking parameters from URL while keeping functional ones.
    
    Args:
        url: The URL to clean
        
    Returns:
        URL with tracking parameters removed
    """
    # Common tracking parameters to remove
    tracking_params = {
        'icid', 'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
        'fbclid', 'gclid', 'msclkid', 'mc_cid', 'mc_eid', '_ga', 'ref', 'source',
        'campaign', 'medium', 'dclid', 'gclsrc', 'gbraid', 'wbraid'
    }
    
    parsed = urlparse(url)
    
    # Parse query parameters
    from urllib.parse import parse_qs, urlencode
    query_params = parse_qs(parsed.query, keep_blank_values=True)
    
    # Filter out tracking parameters
    filtered_params = {k: v for k, v in query_params.items() if k.lower() not in tracking_params}
    
    # Reconstruct query string
    new_query = urlencode(filtered_params, doseq=True) if filtered_params else ''
    
    # Rebuild URL
    clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    if new_query:
        clean_url += f"?{new_query}"
    
    return clean_url

def is_analyzable_url(url):
    """
    Check if URL points to an analyzable web page (not a file download).
    
    Args:
        url: The URL to check
        
    Returns:
        True if URL is analyzable, False otherwise
    """
    # File extensions to exclude
    excluded_extensions = {
        '.css', '.scss', '.sass', '.less',
        '.js', '.mjs', '.map',
        '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
        '.zip', '.rar', '.tar', '.gz', '.7z',
        '.jpg', '.jpeg', '.png', '.gif', '.svg', '.ico', '.webp',
        '.mp3', '.mp4', '.avi', '.mov', '.wmv', '.flv',
        '.csv', '.txt', '.xml', '.json',
        '.exe', '.dmg', '.pkg', '.deb', '.rpm'
    }
    
    parsed = urlparse(url)
    path_lower = parsed.path.lower()
    
    # Check if URL ends with excluded extension
    for ext in excluded_extensions:
        if path_lower.endswith(ext):
            return False
    
    return True


def host_matches_scope(link_host: str, input_host: str) -> bool:
    """Match same domain or subdomain scope."""
    if not link_host or not input_host:
        return False
    return link_host == input_host or link_host.endswith(f".{input_host}")


def _extract_local_name(tag: str) -> str:
    """Return XML local name without namespace."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _read_text_url(url: str, timeout_sec: int = 12, accept: Optional[str] = None) -> Optional[str]:
    """Fetch URL content as text (best effort). Uses a browser-like User-Agent so fewer sites block discovery."""
    headers = {
        "User-Agent": (
            USER_AGENT_CHROME_WIN
        ),
        "Accept": accept or "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    req = Request(url, headers=headers)  # nosec B310
    try:
        with urlopen(req, timeout=timeout_sec) as response:  # nosec B310
            content_type = (response.headers.get("Content-Type") or "").lower()
            body = response.read()
            if len(body) >= 2 and body[0] == 0x1F and body[1] == 0x8B:
                try:
                    body = gzip.decompress(body)
                except OSError:
                    logger.warning("Crawler: gzip decompress failed for url=%s", url)
                    return None
            charset = "utf-8"
            if "charset=" in content_type:
                charset = content_type.split("charset=", 1)[1].split(";", 1)[0].strip() or "utf-8"
            return body.decode(charset, errors="replace")
    except (URLError, TimeoutError, OSError) as ex:
        logger.debug("Crawler: HTTP fetch failed url=%s error=%s", url, ex)
        return None


async def _read_text_url_async(url: str, timeout_sec: int = 12, accept: Optional[str] = None) -> Optional[str]:
    """Fetch URL content as text asynchronously using aiohttp. Avoids thread deadlock issues on Windows."""
    headers = {
        "User-Agent": (
            USER_AGENT_CHROME_WIN
        ),
        "Accept": accept or "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        connector = aiohttp.TCPConnector(ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(url, headers=headers, timeout=timeout_sec) as response:
                if response.status >= 400:
                    return None
                return await response.text(errors="replace")
    except Exception as ex:
        logger.debug("Crawler: Async HTTP fetch failed url=%s error=%s", url, ex)
        return None



async def _playwright_fetch_html(context, target_url: str, timeout_ms: int = 60000) -> Tuple[Optional[str], Optional[str]]:
    """Load page in Playwright; return HTML and final URL for link resolution. Matches audit engine behavior for JS-heavy sites."""
    page = await context.new_page()
    try:
        resp = await page.goto(target_url, wait_until="domcontentloaded", timeout=timeout_ms)
        final_url = page.url
        if resp is not None and resp.status >= 400:
            logger.warning(
                "Crawler: playwright response status crawl_url=%s status=%s",
                target_url,
                resp.status,
            )
        html = await page.content()
        if not html or len(html) < 40:
            return None, None
        return html, final_url
    except Exception as ex:
        logger.warning("Crawler: playwright navigation failed crawl_url=%s error=%s", target_url, ex)
        return None, None
    finally:
        await page.close()


def _extract_links_from_html(html: str, base_url: str):
    """Extract absolute links via shared HTML helper."""
    links = []
    for absolute in extract_links_from_html(html or "", base_url=base_url):
        try:
            links.append(normalize_url(absolute))
        except Exception:
            continue
    return links


def _extract_links_from_result_links(result_links, base_url: str):
    """Extract absolute links from crawl result metadata when available."""
    links = []
    if not result_links:
        return links

    candidates = []
    if isinstance(result_links, dict):
        for value in result_links.values():
            if isinstance(value, list):
                candidates.extend(value)
            elif value:
                candidates.append(value)
    elif isinstance(result_links, list):
        candidates = result_links
    else:
        candidates = [result_links]

    for candidate in candidates:
        raw = None
        if isinstance(candidate, str):
            raw = candidate.strip()
        elif isinstance(candidate, dict):
            raw = (
                candidate.get("href")
                or candidate.get("url")
                or candidate.get("link")
            )
            raw = str(raw).strip() if raw is not None else None
        if not raw:
            continue

        lowered = raw.lower()
        if lowered.startswith(("javascript:", "mailto:", "tel:")):
            continue

        try:
            links.append(normalize_url(urljoin(base_url, raw)))
        except Exception:
            continue
    return links


async def _crawl_html_with_retry(
    crawler: AsyncWebCrawler,
    target_url: str,
    run_cfg: CrawlerRunConfig,
    max_attempts: int = 3,
):
    """Run crawl4ai with bounded retries and return html/status/final_url/links."""
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            result = await asyncio.wait_for(crawler.arun(url=target_url, config=run_cfg), timeout=70)
            if getattr(result, "success", False):
                final_url = getattr(result, "url", target_url) or target_url
                result_links = _extract_links_from_result_links(getattr(result, "links", None), final_url)
                return (
                    result.html or "",
                    getattr(result, "status_code", None),
                    final_url,
                    result_links,
                    attempt - 1,
                    None,
                )
            last_error = RuntimeError(
                f"crawl4ai unsuccessful status={getattr(result, 'status_code', None)}"
            )
        except Exception as crawl_error:
            last_error = crawl_error
        if attempt < max_attempts:
            await asyncio.sleep(min(2 * attempt, 5))
    return "", None, target_url, [], max_attempts - 1, last_error


def collect_sitemap_candidate_urls(
    site_root: str, robots_text: Optional[str] = None
) -> Dict[str, Any]:
    """Build HTTP sitemap fetch targets from well-known paths + robots.txt."""
    defaults = [
        f"{site_root}/sitemap.xml",
        f"{site_root}/sitemap_index.xml",
        f"{site_root}/sitemap-index.xml",
        f"{site_root}/sitemap/sitemap.xml",
    ]
    robots_refs: List[str] = []
    for line in str(robots_text or "").splitlines():
        stripped = line.strip()
        if not stripped.lower().startswith("sitemap:"):
            continue
        sitemap_url = stripped.split(":", 1)[1].strip()
        if sitemap_url:
            robots_refs.append(urljoin(f"{site_root}/", sitemap_url))
    return {
        "candidates": list(dict.fromkeys([*defaults, *robots_refs])),
        "robots_fetched": bool(robots_text),
        "robots_sitemap_refs": len(robots_refs),
        "extraction_method": "http_sitemap_xml_loc",
        "extraction_how": (
            "HTTP fetch robots.txt Sitemap: lines and sitemap.xml "
            "<urlset>/<loc> (same-host, no Chrome)"
        ),
    }


async def _discover_sitemap_urls(base_url: str, input_host: str, max_links: int, audit_logger=None):
    """Discover URLs from sitemap files and robots.txt sitemap declarations."""
    discovered = set()
    parsed_base = urlparse(base_url)
    site_root = f"{parsed_base.scheme}://{parsed_base.netloc}"

    robots_url = f"{site_root}/robots.txt"
    robots_text = await _read_text_url_async(robots_url)
    candidate_meta = collect_sitemap_candidate_urls(site_root, robots_text)

    queue = deque(candidate_meta["candidates"])
    visited_sitemaps = set()
    while queue and len(discovered) < max_links:
        sitemap_url = queue.popleft()
        if sitemap_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sitemap_url)

        sitemap_text = await _read_text_url_async(
            sitemap_url,
            12,
            "application/xml,text/xml,text/plain,*/*;q=0.8",
        )
        if not sitemap_text:
            continue
        if sitemap_text.startswith("\ufeff"):
            sitemap_text = sitemap_text.lstrip("\ufeff")

        try:
            root = ET.fromstring(sitemap_text)
        except ET.ParseError:
            continue

        root_name = _extract_local_name(root.tag).lower()
        if root_name == "sitemapindex":
            for node in root.iter():
                if _extract_local_name(node.tag).lower() != "loc":
                    continue
                child_sitemap = (node.text or "").strip()
                if child_sitemap and child_sitemap not in visited_sitemaps:
                    queue.append(child_sitemap)
            continue

        if root_name != "urlset":
            continue

        for node in root.iter():
            if _extract_local_name(node.tag).lower() != "loc":
                continue
            raw_url = (node.text or "").strip()
            if not raw_url:
                continue
            parsed_url = urlparse(raw_url)
            link_host = normalize_host(parsed_url.netloc)
            if parsed_url.scheme not in ("http", "https") or not host_matches_scope(link_host, input_host):
                continue
            if not is_analyzable_url(raw_url):
                continue
            clean_url = remove_tracking_params(raw_url)
            discovered.add(normalize_url(clean_url))
            if len(discovered) >= max_links:
                break

    logger.info(
        "Crawler: sitemap discovery completed base_url=%s sitemap_files=%s "
        "sitemap_urls=%s method=%s robots_fetched=%s robots_sitemap_refs=%s",
        base_url,
        len(visited_sitemaps),
        len(discovered),
        candidate_meta["extraction_method"],
        candidate_meta["robots_fetched"],
        candidate_meta["robots_sitemap_refs"],
    )
    if audit_logger:
        audit_logger.info(
            "Crawler: sitemap discovery completed",
            {
                "event": "crawler_sitemap_done",
                "crawl_url": base_url,
                "sitemap_files": len(visited_sitemaps),
                "sitemap_urls": len(discovered),
                "extraction_method": candidate_meta["extraction_method"],
                "extraction_how": candidate_meta["extraction_how"],
                "robots_fetched": candidate_meta["robots_fetched"],
                "robots_sitemap_refs": candidate_meta["robots_sitemap_refs"],
                "candidate_count": len(candidate_meta["candidates"]),
            },
        )
    return discovered

async def crawl_page(
    url,
    audit_logger=None,
    *,
    max_links: int = 500,
    deadline: Optional[float] = None,
    discovery_budget_s: Optional[float] = None,
    audit_session_id: Optional[str] = None,
    progress_callback: Optional[ProgressCallback] = None,
):
    """
    Crawls pages and extracts same-domain URLs (BFS).

    Stops when ``max_links`` is reached, the discovery budget expires, or the
    audit is cancelled. Returns a ``CrawlResult`` (list subclass) with
    ``discovery_truncated`` / ``cancelled`` flags.
    """
    start = time.time()
    budget_s = _discovery_budget_s(discovery_budget_s)
    effective_deadline = (
        float(deadline)
        if deadline is not None
        else (time.monotonic() + budget_s)
    )
    discovery_truncated = False
    cancelled = False
    last_progress_mono = time.monotonic()
    last_progress_count = 0
    PROGRESS_INTERVAL_S = 15.0
    PROGRESS_EVERY_N = 25

    parsed_input = urlparse(url)
    input_host = normalize_host(parsed_input.netloc)
    input_scheme = parsed_input.scheme or "https"

    unique_urls = set()
    pages_crawled = 0

    non_http = 0
    other_domain = 0
    non_analyzable = 0
    tracking_stripped = 0
    navigation_failures = 0
    retry_attempts_used = 0

    def _is_cancelled() -> bool:
        if not audit_session_id:
            return False
        try:
            from core.audit.orchestrator import ComprehensiveAuditService

            return bool(ComprehensiveAuditService.is_audit_cancelled(audit_session_id))
        except Exception:
            return False

    async def _emit_progress(*, force: bool = False) -> None:
        nonlocal last_progress_mono, last_progress_count
        found = len(unique_urls)
        now = time.monotonic()
        due_time = (now - last_progress_mono) >= PROGRESS_INTERVAL_S
        due_count = found - last_progress_count >= PROGRESS_EVERY_N
        if not force and not due_time and not due_count:
            return
        last_progress_mono = now
        last_progress_count = found
        activity = f"Discovering URLs… {found} found"
        if progress_callback is not None:
            try:
                await progress_callback(
                    found=found,
                    pages_crawled=pages_crawled,
                    truncated=discovery_truncated,
                    activity=activity,
                )
            except Exception as prog_err:
                logger.debug("Discovery progress callback failed: %s", prog_err)
        if audit_session_id:
            try:
                from core.realtime.websocket_manager import websocket_manager

                await websocket_manager.send_audit_status_update(
                    audit_session_id,
                    {
                        "status": "RUNNING",
                        "progress_percentage": 0,
                        "current_activity": activity,
                        "url": url,
                        "total_urls": found,
                        "completed_urls": 0,
                        "discovered_urls": found,
                        "pages_crawled": pages_crawled,
                        "discovery_truncated": discovery_truncated,
                    },
                )
            except Exception as ws_err:
                logger.debug("Discovery progress websocket failed: %s", ws_err)

    if audit_logger:
        audit_logger.info(
            "Crawler: starting URL discovery",
            {
                "event": "crawler_start",
                "crawl_url": url,
                "host": input_host,
                "discovery_budget_s": budget_s,
            },
        )

    from core.audit.crawler_cache import load_cached_urls

    cached_urls = load_cached_urls(input_host)
    if cached_urls:
        try:
            logger.info(
                "Crawler: using cached URL discovery for host=%s (%s URLs)",
                input_host,
                len(cached_urls),
            )
            if audit_logger:
                audit_logger.info(
                    "Crawler: using cached URL discovery for host",
                    {
                        "event": "crawler_cache_hit",
                        "host": input_host,
                        "url_count": len(cached_urls),
                    },
                )

            imported_urls = set()
            for url_cand in cached_urls:
                if not url_cand.startswith(("http://", "https://")):
                    continue
                clean_url = remove_tracking_params(url_cand)
                normalized_url = normalize_url(clean_url)
                parsed_cand = urlparse(normalized_url)
                cand_host = normalize_host(parsed_cand.netloc)
                if host_matches_scope(cand_host, input_host) and is_analyzable_url(
                    normalized_url
                ):
                    imported_urls.add(normalized_url)

            if imported_urls:
                clean_seed = remove_tracking_params(url)
                imported_urls.add(normalize_url(clean_seed))

                url_list = sorted(imported_urls)
                if len(url_list) > max_links:
                    url_list = url_list[:max_links]

                elapsed_ms = int((time.time() - start) * 1000)
                logger.info(
                    "Crawler: URL discovery completed via cache in %sms (%s URLs)",
                    elapsed_ms,
                    len(url_list),
                )
                if audit_logger:
                    audit_logger.info(
                        "Crawler: URL discovery completed via cache",
                        {
                            "event": "crawler_done",
                            "crawl_url": url,
                            "unique_urls": len(url_list),
                            "discovered_urls": len(url_list),
                            "pages_crawled": 0,
                            "filtered": {
                                "non_http": 0,
                                "other_domain": 0,
                                "non_analyzable": 0,
                                "tracking_params_stripped": 0,
                                "navigation_failures": 0,
                                "retry_attempts_used": 0,
                            },
                            "elapsed_ms": elapsed_ms,
                            "sample_urls": url_list[:10],
                            "cache_hit": True,
                        },
                    )
                return CrawlResult(url_list)
        except Exception as cache_err:
            logger.warning(
                "Crawler: failed to use URL discovery cache: %s. Falling back to live crawl.",
                cache_err,
            )

    sitemap_urls = await _discover_sitemap_urls(
        url, input_host, max_links, audit_logger=audit_logger
    )
    unique_urls.update(sitemap_urls)

    queue = deque([url])
    seen_pages = {normalize_url(remove_tracking_params(url))}
    for sitemap_url in sitemap_urls:
        if sitemap_url not in seen_pages:
            seen_pages.add(sitemap_url)
            queue.append(sitemap_url)
        if len(queue) >= max_links:
            break

    try:
        CONCURRENCY = 15
        sem = asyncio.Semaphore(CONCURRENCY)

        def is_internal_url(candidate_url: str) -> bool:
            try:
                parsed = urlparse(candidate_url)
                link_host = normalize_host(parsed.netloc)
                return host_matches_scope(link_host, input_host)
            except Exception:
                return False

        async def fetch_and_extract_links(
            session: aiohttp.ClientSession, target_url: str
        ) -> Tuple[str, list]:
            nonlocal navigation_failures
            headers = {
                "User-Agent": (
                    USER_AGENT_CHROME_WIN
                )
            }
            async with sem:
                nav_start = time.time()
                try:
                    async with session.get(
                        target_url, headers=headers, timeout=12, allow_redirects=True
                    ) as response:
                        status_code = response.status
                        nav_ms = int((time.time() - nav_start) * 1000)

                        if status_code != 200:
                            navigation_failures += 1
                            return target_url, []

                        if audit_logger:
                            audit_logger.info(
                                "Crawler: page loaded",
                                {
                                    "event": "crawler_loaded",
                                    "crawl_url": target_url,
                                    "final_url": str(response.url),
                                    "status": status_code,
                                    "navigation_ms": nav_ms,
                                },
                            )

                        html = await response.text(errors="ignore")
                        soup = BeautifulSoup(html, "html.parser")

                        extracted = []
                        for a in soup.find_all("a", href=True):
                            extracted.append(a["href"])
                        return target_url, extracted
                except Exception as ex:
                    navigation_failures += 1
                    logger.warning(
                        "Crawler: parallel fetch failed target_url=%s error=%s",
                        target_url,
                        ex,
                    )
                    return target_url, []

        connector = aiohttp.TCPConnector(limit=CONCURRENCY, ssl=False)
        async with aiohttp.ClientSession(connector=connector) as session:
            while queue and len(unique_urls) < max_links:
                if _is_cancelled():
                    cancelled = True
                    discovery_truncated = True
                    logger.info(
                        "Crawler: cancelled mid-discovery crawl_url=%s found=%s",
                        url,
                        len(unique_urls),
                    )
                    break
                if time.monotonic() >= effective_deadline:
                    discovery_truncated = True
                    logger.warning(
                        "Crawler: discovery budget expired crawl_url=%s found=%s budget_s=%s",
                        url,
                        len(unique_urls),
                        budget_s,
                    )
                    if audit_logger:
                        audit_logger.warning(
                            "Crawler: discovery budget expired; returning partial URL set",
                            {
                                "event": "crawler_budget_expired",
                                "crawl_url": url,
                                "unique_urls": len(unique_urls),
                                "discovery_budget_s": budget_s,
                            },
                        )
                    break

                current_batch = []
                while queue and len(current_batch) < CONCURRENCY:
                    u = queue.popleft()
                    if u not in seen_pages:
                        seen_pages.add(u)
                    current_batch.append(u)

                if not current_batch:
                    break

                pages_crawled += len(current_batch)

                tasks = [fetch_and_extract_links(session, u) for u in current_batch]
                results = await asyncio.gather(*tasks)

                for parent_url, extracted_links in results:
                    for link in extracted_links:
                        resolved = urljoin(parent_url, link)
                        parsed_link = urlparse(resolved)
                        link_scheme = parsed_link.scheme or input_scheme

                        if not is_internal_url(resolved):
                            other_domain += 1
                            continue
                        if link_scheme not in ("http", "https"):
                            non_http += 1
                            continue
                        if not is_analyzable_url(resolved):
                            non_analyzable += 1
                            continue

                        clean_url = remove_tracking_params(resolved)
                        if clean_url != resolved:
                            tracking_stripped += 1

                        normalized_url = normalize_url(clean_url)
                        if normalized_url not in unique_urls:
                            unique_urls.add(normalized_url)
                        if (
                            normalized_url not in seen_pages
                            and len(seen_pages) < max_links
                        ):
                            seen_pages.add(normalized_url)
                            queue.append(normalized_url)

                if audit_logger:
                    percentage = (
                        int((len(unique_urls) / max_links) * 100) if max_links > 0 else 0
                    )
                    if percentage > 100:
                        percentage = 100
                    audit_logger.info(
                        "Crawler: crawl progress",
                        {
                            "event": "crawler_progress",
                            "crawl_url": url,
                            "pages_crawled": pages_crawled,
                            "queue_size": len(queue),
                            "unique_urls": len(unique_urls),
                            "retry_attempts_used": retry_attempts_used,
                            "navigation_failures": navigation_failures,
                            "percentage": percentage,
                        },
                    )
                await _emit_progress()
                await asyncio.sleep(0.05)

    except Exception as e:
        logger.error(
            "Crawler: error crawling page crawl_url=%s error_type=%s error=%s",
            url,
            type(e).__name__,
            str(e),
        )
        if audit_logger:
            audit_logger.error(
                "Crawler: error crawling page",
                {
                    "event": "crawler_error",
                    "crawl_url": url,
                    "error": str(e),
                    "error_type": type(e).__name__,
                },
            )

    url_list = sorted(list(unique_urls))

    elapsed_ms = int((time.time() - start) * 1000)
    logger.info(
        "Crawler: URL discovery completed crawl_url=%s unique_urls=%s pages_crawled=%s "
        "elapsed_ms=%s discovery_truncated=%s cancelled=%s "
        "filtered_non_http=%s filtered_other_domain=%s filtered_non_analyzable=%s "
        "tracking_params_stripped=%s retry_attempts_used=%s navigation_failures=%s",
        url,
        len(url_list),
        pages_crawled,
        elapsed_ms,
        discovery_truncated,
        cancelled,
        non_http,
        other_domain,
        non_analyzable,
        tracking_stripped,
        retry_attempts_used,
        navigation_failures,
    )
    if audit_logger:
        audit_logger.info(
            "Crawler: URL discovery completed",
            {
                "event": "crawler_done",
                "crawl_url": url,
                "unique_urls": len(url_list),
                "discovered_urls": len(url_list),
                "pages_crawled": pages_crawled,
                "discovery_truncated": discovery_truncated,
                "cancelled": cancelled,
                "filtered": {
                    "non_http": non_http,
                    "other_domain": other_domain,
                    "non_analyzable": non_analyzable,
                    "tracking_params_stripped": tracking_stripped,
                    "navigation_failures": navigation_failures,
                    "retry_attempts_used": retry_attempts_used,
                },
                "elapsed_ms": elapsed_ms,
                "sample_urls": url_list[:10],
            },
        )

    await _emit_progress(force=True)

    from core.audit.crawler_cache import save_cached_urls

    save_cached_urls(input_host, url, url_list)

    return CrawlResult(
        url_list,
        discovery_truncated=discovery_truncated,
        cancelled=cancelled,
    )


def main():
    if len(sys.argv) > 1:
        target_url = sys.argv[1]
    else:
        target_url = input("Enter the URL to crawl: ").strip()

    if not target_url.startswith(("http://", "https://")):
        print("Error: URL must start with http:// or https://")
        sys.exit(1)

    url_list = asyncio.run(crawl_page(target_url))
    urls_json = json.dumps(list(url_list), indent=2, ensure_ascii=False)
    print("\n" + urls_json)
    print(f"\nSuccessfully crawled {len(url_list)} unique URLs")


if __name__ == "__main__":
    main()
