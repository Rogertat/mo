import asyncio
from collections import deque
import gzip
import json
import logging
import re
import sys
import time
from typing import Optional, Tuple
from urllib.error import URLError
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET
try:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    from crawl4ai.extraction_strategy import NoExtractionStrategy
    CRAWL4AI_AVAILABLE = True
    CRAWL4AI_IMPORT_ERROR = ""
except ImportError as import_error:
    # Keep crawler importable even when optional crawl4ai dependency is missing.
    AsyncWebCrawler = None
    BrowserConfig = None
    CacheMode = None
    CrawlerRunConfig = None
    NoExtractionStrategy = None
    CRAWL4AI_AVAILABLE = False
    CRAWL4AI_IMPORT_ERROR = str(import_error)

logger = logging.getLogger(__name__)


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
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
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
    """Extract absolute links from navigation anchors only."""
    links = []
    for match in re.finditer(r'<a\b[^>]*\bhref=["\']([^"\']+)["\']', html or "", re.I):
        raw = (match.group(1) or "").strip()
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


async def _discover_sitemap_urls(base_url: str, input_host: str, max_links: int, audit_logger=None):
    """Discover URLs from sitemap files and robots.txt sitemap declarations."""
    discovered = set()
    parsed_base = urlparse(base_url)
    site_root = f"{parsed_base.scheme}://{parsed_base.netloc}"

    sitemap_candidates = [
        f"{site_root}/sitemap.xml",
        f"{site_root}/sitemap_index.xml",
        f"{site_root}/sitemap-index.xml",
        f"{site_root}/sitemap/sitemap.xml",
    ]

    robots_url = f"{site_root}/robots.txt"
    robots_text = await asyncio.to_thread(_read_text_url, robots_url)
    if robots_text:
        for line in robots_text.splitlines():
            line = line.strip()
            if line.lower().startswith("sitemap:"):
                sitemap_url = line.split(":", 1)[1].strip()
                if sitemap_url:
                    sitemap_candidates.append(urljoin(f"{site_root}/", sitemap_url))

    queue = deque(dict.fromkeys(sitemap_candidates))
    visited_sitemaps = set()
    while queue and len(discovered) < max_links:
        sitemap_url = queue.popleft()
        if sitemap_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sitemap_url)

        sitemap_text = await asyncio.to_thread(
            _read_text_url,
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
        "Crawler: sitemap discovery completed base_url=%s sitemap_files=%s sitemap_urls=%s",
        base_url,
        len(visited_sitemaps),
        len(discovered),
    )
    if audit_logger:
        audit_logger.info(
            "Crawler: sitemap discovery completed",
            {
                "event": "crawler_sitemap_done",
                "crawl_url": base_url,
                "sitemap_files": len(visited_sitemaps),
                "sitemap_urls": len(discovered),
            },
        )
    return discovered

async def crawl_page(url, audit_logger=None, *, max_links: int = 500):
    """
    Crawls a single page and extracts all same-domain URLs.
    
    Args:
        url: The URL to crawl
        
    Returns:
        List of unique URLs found on the page
    """
    start = time.time()
    # Parse the input URL to get the domain
    parsed_input = urlparse(url)
    input_host = normalize_host(parsed_input.netloc)
    input_scheme = parsed_input.scheme or "https"
    
    unique_urls = set()
    pages_crawled = 0

    # Counters must be defined outside try so failures still log safely
    non_http = 0
    other_domain = 0
    non_analyzable = 0
    tracking_stripped = 0
    navigation_failures = 0
    retry_attempts_used = 0

    if audit_logger:
        audit_logger.info(
            "Crawler: starting URL discovery",
            {
                "event": "crawler_start",
                "crawl_url": url,
                "host": input_host,
            },
        )

    sitemap_urls = await _discover_sitemap_urls(url, input_host, max_links, audit_logger=audit_logger)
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
        if CRAWL4AI_AVAILABLE:
            browser_cfg = BrowserConfig(
                browser_type="chromium",
                headless=True,
                verbose=False,
                extra_args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-extensions",
                ],
            )
            run_cfg = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                extraction_strategy=NoExtractionStrategy(),
                page_timeout=60000,
                wait_until="domcontentloaded",
                scan_full_page=False,
                simulate_user=False,
                magic=False,
            )
            fallback_run_cfg = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                extraction_strategy=NoExtractionStrategy(),
                page_timeout=60000,
                wait_until="networkidle",
                scan_full_page=False,
                simulate_user=False,
                magic=False,
            )

            async with AsyncWebCrawler(config=browser_cfg) as crawler:
                while queue and len(unique_urls) < max_links:
                    current_url = queue.popleft()
                    pages_crawled += 1

                    nav_start = time.time()
                    html, status_code, final_url, result_links, retry_count, crawl_error = await _crawl_html_with_retry(
                        crawler, current_url, run_cfg, max_attempts=3
                    )
                    retry_attempts_used += retry_count
                    if crawl_error is not None:
                        navigation_failures += 1
                        logger.warning(
                            "Crawler: page navigation failed crawl_url=%s target_url=%s error=%s",
                            url,
                            current_url,
                            str(crawl_error),
                        )
                        continue

                    nav_ms = int((time.time() - nav_start) * 1000)
                    if audit_logger:
                        audit_logger.info(
                            "Crawler: page loaded",
                            {
                                "event": "crawler_loaded",
                                "crawl_url": current_url,
                                "final_url": final_url,
                                "status": status_code,
                                "navigation_ms": nav_ms,
                            },
                        )

                    html_links = _extract_links_from_html(html, final_url or current_url)
                    links = list(dict.fromkeys(html_links + result_links))
                    raw_candidate_count = len(links)

                    if raw_candidate_count == 0:
                        logger.info(
                            "Crawler: no links from primary pass; retrying with networkidle crawl_url=%s target_url=%s",
                            url,
                            current_url,
                        )
                        fallback_html, _, fallback_final_url, fallback_result_links, fallback_retry_count, fallback_error = await _crawl_html_with_retry(
                            crawler, current_url, fallback_run_cfg, max_attempts=1
                        )
                        retry_attempts_used += fallback_retry_count
                        if fallback_error is None:
                            fallback_html_links = _extract_links_from_html(fallback_html, fallback_final_url or current_url)
                            links = list(dict.fromkeys(links + fallback_html_links + fallback_result_links))
                            raw_candidate_count = len(links)
                            logger.info(
                                "Crawler: fallback pass recovered links crawl_url=%s target_url=%s candidate_count=%s",
                                url,
                                current_url,
                                raw_candidate_count,
                            )

                    if len(links) > max_links:
                        links = links[:max_links]
                        logger.info(
                            "Crawler: link list truncated crawl_url=%s target_url=%s raw_candidates=%s kept=%s max_links=%s",
                            url,
                            current_url,
                            raw_candidate_count,
                            len(links),
                            max_links,
                        )
                        if audit_logger:
                            audit_logger.warning(
                                "Crawler: link list truncated for performance",
                                {
                                    "event": "crawler_links_truncated",
                                    "crawl_url": current_url,
                                    "max_links": max_links,
                                    "original_count": raw_candidate_count,
                                },
                            )
                    logger.info(
                        "Crawler: candidate links from DOM crawl_url=%s target_url=%s candidate_count=%s max_links=%s",
                        url,
                        current_url,
                        raw_candidate_count,
                        max_links,
                    )
                    if audit_logger:
                        audit_logger.info(
                            "Crawler: extracted candidate links",
                            {
                                "event": "crawler_extracted_links",
                                "crawl_url": current_url,
                                "count": len(links),
                                "max_links": max_links,
                            },
                        )

                    for absolute_url in links:
                        parsed_url = urlparse(absolute_url)
                        link_scheme = parsed_url.scheme or input_scheme
                        link_host = normalize_host(parsed_url.netloc)

                        if not host_matches_scope(link_host, input_host):
                            other_domain += 1
                            continue
                        if link_scheme not in ("http", "https"):
                            non_http += 1
                            continue
                        if not is_analyzable_url(absolute_url):
                            non_analyzable += 1
                            continue

                        clean_url = remove_tracking_params(absolute_url)
                        if clean_url != absolute_url:
                            tracking_stripped += 1
                        normalized_url = normalize_url(clean_url)
                        if normalized_url not in unique_urls:
                            unique_urls.add(normalized_url)
                        if normalized_url not in seen_pages and len(seen_pages) < max_links:
                            seen_pages.add(normalized_url)
                            queue.append(normalized_url)

                    if pages_crawled % 25 == 0:
                        logger.info(
                            "Crawler: progress crawl_url=%s pages_crawled=%s queue_size=%s unique_urls=%s retries_used=%s nav_failures=%s",
                            url,
                            pages_crawled,
                            len(queue),
                            len(unique_urls),
                            retry_attempts_used,
                            navigation_failures,
                        )
                        if audit_logger:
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
                                },
                            )
        else:
            logger.warning(
                "Crawler: crawl4ai unavailable, using HTTP fetch plus Playwright fallback. import_error=%s",
                CRAWL4AI_IMPORT_ERROR,
            )
            if audit_logger:
                audit_logger.warning(
                    "Crawler: crawl4ai unavailable; using HTTP plus optional Playwright for discovery",
                    {
                        "event": "crawler_fallback_http_mode",
                        "import_error": CRAWL4AI_IMPORT_ERROR,
                    },
                )

            pw = None
            browser = None
            context = None
            try:
                from playwright.async_api import async_playwright

                pw = await async_playwright().start()
                browser = await pw.chromium.launch(
                    headless=True,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                        "--disable-extensions",
                        "--ignore-certificate-errors",
                    ],
                )
                context = await browser.new_context(
                    ignore_https_errors=True,
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    ),
                    viewport={"width": 1280, "height": 720},
                )
                logger.info("Crawler: Playwright discovery pool ready crawl_url=%s", url)
                if audit_logger:
                    audit_logger.info(
                        "Crawler: Playwright discovery pool started",
                        {"event": "crawler_playwright_pool_started", "crawl_url": url},
                    )
            except Exception as pw_err:
                logger.warning(
                    "Crawler: Playwright discovery pool not started; HTTP-only. error=%s",
                    pw_err,
                )
                if audit_logger:
                    audit_logger.warning(
                        "Crawler: Playwright discovery unavailable",
                        {"event": "crawler_playwright_pool_failed", "crawl_url": url, "error": str(pw_err)},
                    )
                if browser is not None:
                    try:
                        await browser.close()
                    except Exception:
                        pass
                if pw is not None:
                    try:
                        await pw.stop()
                    except Exception:
                        pass
                pw = None
                browser = None
                context = None

            try:
                while queue and len(unique_urls) < max_links:
                    current_url = queue.popleft()
                    pages_crawled += 1
                    nav_start = time.time()
                    html = await asyncio.to_thread(_read_text_url, current_url)
                    link_base = current_url
                    used_playwright = False
                    if not html and context is not None:
                        html, final_u = await _playwright_fetch_html(context, current_url)
                        if html:
                            used_playwright = True
                            link_base = final_u or current_url
                            logger.info(
                                "Crawler: Playwright loaded page for link extraction target_url=%s",
                                current_url,
                            )
                    nav_ms = int((time.time() - nav_start) * 1000)

                    if not html:
                        navigation_failures += 1
                        continue

                    try:
                        parsed_link_base = urlparse(link_base)
                        if host_matches_scope(normalize_host(parsed_link_base.netloc), input_host):
                            unique_urls.add(normalize_url(remove_tracking_params(link_base)))
                    except Exception:
                        pass

                    links = _extract_links_from_html(html, link_base)
                    raw_candidate_count = len(links)
                    if len(links) > max_links:
                        links = links[:max_links]

                    if audit_logger:
                        audit_logger.info(
                            "Crawler: page loaded (http fallback)",
                            {
                                "event": "crawler_loaded_http_fallback",
                                "crawl_url": current_url,
                                "navigation_ms": nav_ms,
                                "candidates": raw_candidate_count,
                                "playwright": used_playwright,
                            },
                        )

                    for absolute_url in links:
                        parsed_url = urlparse(absolute_url)
                        link_scheme = parsed_url.scheme or input_scheme
                        link_host = normalize_host(parsed_url.netloc)

                        if not host_matches_scope(link_host, input_host):
                            other_domain += 1
                            continue
                        if link_scheme not in ("http", "https"):
                            non_http += 1
                            continue
                        if not is_analyzable_url(absolute_url):
                            non_analyzable += 1
                            continue

                        clean_url = remove_tracking_params(absolute_url)
                        if clean_url != absolute_url:
                            tracking_stripped += 1
                        normalized_url = normalize_url(clean_url)
                        if normalized_url not in unique_urls:
                            unique_urls.add(normalized_url)
                        if normalized_url not in seen_pages and len(seen_pages) < max_links:
                            seen_pages.add(normalized_url)
                            queue.append(normalized_url)
            finally:
                if context is not None:
                    try:
                        await context.close()
                    except Exception:
                        pass
                if browser is not None:
                    try:
                        await browser.close()
                    except Exception:
                        pass
                if pw is not None:
                    try:
                        await pw.stop()
                    except Exception:
                        pass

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
    
    # Convert set to sorted list
    url_list = sorted(list(unique_urls))

    elapsed_ms = int((time.time() - start) * 1000)
    logger.info(
        "Crawler: URL discovery completed crawl_url=%s unique_urls=%s pages_crawled=%s elapsed_ms=%s "
        "filtered_non_http=%s filtered_other_domain=%s filtered_non_analyzable=%s tracking_params_stripped=%s "
        "retry_attempts_used=%s navigation_failures=%s",
        url,
        len(url_list),
        pages_crawled,
        elapsed_ms,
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
                "pages_crawled": pages_crawled,
                "filtered": {
                    "non_http": non_http,
                    "other_domain": other_domain,
                    "non_analyzable": non_analyzable,
                    "tracking_params_stripped": tracking_stripped,
                    "navigation_failures": navigation_failures,
                    "retry_attempts_used": retry_attempts_used,
                },
                "elapsed_ms": elapsed_ms,
                # Don't send full list (can be huge); sample first few
                "sample_urls": url_list[:10],
            },
        )

    return url_list

def main():
    # Get URL from command line or prompt user
    if len(sys.argv) > 1:
        target_url = sys.argv[1]
    else:
        target_url = input("Enter the URL to crawl: ").strip()
    
    # Validate URL
    if not target_url.startswith(('http://', 'https://')):
        print("Error: URL must start with http:// or https://")
        sys.exit(1)
    
    # Run the crawler
    url_list = asyncio.run(crawl_page(target_url))
    
    # Store as JSON in memory (list only)
    urls_json = json.dumps(url_list, indent=2, ensure_ascii=False)
    
    # Print the JSON list
    print("\n" + urls_json)
    print(f"\nSuccessfully crawled {len(url_list)} unique URLs")

if __name__ == "__main__":
    main()