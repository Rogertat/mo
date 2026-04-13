import asyncio
import json
import logging
import sys
import time
from playwright.async_api import async_playwright
from urllib.parse import urljoin, urlparse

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
    path = parsed.path
    
    # Always remove trailing slash to normalize URLs
    # This makes https://example.com and https://example.com/ the same
    if path.endswith('/') and len(path) > 1:
        path = path.rstrip('/')
    
    # Rebuild URL
    normalized = f"{parsed.scheme}://{parsed.netloc}{path}"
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
    
    # Set to store unique URLs
    unique_urls = set()

    # Counters must be defined outside try so failures still log safely
    filtered_out = 0
    non_http = 0
    other_domain = 0
    non_analyzable = 0
    tracking_stripped = 0
    
    async with async_playwright() as p:
        # Launch browser
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        try:
            if audit_logger:
                audit_logger.info(
                    "Crawler: starting URL discovery",
                    {
                        "event": "crawler_start",
                        "crawl_url": url,
                        "host": input_host,
                    },
                )
            
            # Navigate to the page
            nav_start = time.time()
            # Some modern sites never reach "networkidle" due to long-polling, personalization, etc.
            # Use domcontentloaded for reliability, then wait briefly for network to settle (best-effort).
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            try:
                await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                # Best-effort only; continue even if network never becomes idle
                pass
            nav_ms = int((time.time() - nav_start) * 1000)
            if audit_logger:
                audit_logger.info(
                    "Crawler: page loaded",
                    {
                        "event": "crawler_loaded",
                        "crawl_url": url,
                        "final_url": getattr(page, "url", None),
                        "status": getattr(resp, "status", None) if resp else None,
                        "navigation_ms": nav_ms,
                    },
                )
            
            # Extract links primarily from navigation elements, with a safe fallback
            links = await page.evaluate("""
                () => {
                    // Define navigation selectors - comprehensive list
                    const navSelectors = [
                        'nav', 'header',
                        '[role="navigation"]',
                        '.nav', '.navigation', '.navbar', '.nav-bar',
                        '.menu', '.main-menu', '.primary-menu', '.primary-nav',
                        '.site-nav', '.site-navigation', '.site-menu',
                        '.header-nav', '.header-menu', '.header-navigation',
                        '.top-nav', '.top-menu', '.top-navigation',
                        '.mega-menu', '.megamenu',
                        '#nav', '#navigation', '#navbar', '#menu',
                        '#main-menu', '#primary-menu', '#primary-nav',
                        '#site-nav', '#site-navigation', '#site-menu',
                        '#header-nav', '#header-menu', '#top-nav',
                        '[class*="nav"]', '[class*="menu"]',
                        '[id*="nav"]', '[id*="menu"]',
                        '.desktop-nav', '.mobile-nav',
                        '.global-nav', '.global-menu',
                        '.utility-nav', '.utility-menu'
                    ];
                    
                    const links = new Set();
                    
                    // Try each selector
                    navSelectors.forEach(selector => {
                        try {
                            const elements = document.querySelectorAll(selector);
                            elements.forEach(element => {
                                // Get all links within this navigation element
                                const anchors = element.querySelectorAll('a[href]');
                                anchors.forEach(a => links.add(a.href));
                            });
                        } catch (e) {
                            // Skip invalid selectors
                        }
                    });

                    // Fallback: if we didn't find enough links in nav areas,
                    // also collect all same-page anchors to better support
                    // sites with custom or non-semantic navigation markup.
                    if (links.size < 5) {
                        const allAnchors = document.querySelectorAll('a[href]');
                        allAnchors.forEach(a => {
                            try {
                                links.add(a.href);
                            } catch (e) {
                                // Ignore bad hrefs
                            }
                        });
                    }
                    
                    return Array.from(links);
                }
            """)

            raw_candidate_count = len(links) if isinstance(links, list) else 0
            if isinstance(links, list) and len(links) > max_links:
                # Avoid massive payloads / slowdowns on link-heavy pages
                links = links[:max_links]
                logger.info(
                    "Crawler: link list truncated crawl_url=%s raw_candidates=%s kept=%s max_links=%s",
                    url,
                    raw_candidate_count,
                    len(links),
                    max_links,
                )
                if audit_logger:
                    audit_logger.warning(
                        "Crawler: link list truncated for performance",
                        {
                            "event": "crawler_links_truncated",
                            "max_links": max_links,
                            "original_count": raw_candidate_count,
                        },
                    )
            logger.info(
                "Crawler: candidate links from DOM crawl_url=%s candidate_count=%s max_links=%s",
                url,
                raw_candidate_count,
                max_links,
            )
            if audit_logger:
                audit_logger.info(
                    "Crawler: extracted candidate links",
                    {
                        "event": "crawler_extracted_links",
                        "count": len(links) if isinstance(links, list) else 0,
                        "max_links": max_links,
                    },
                )
            
            # Process each link
            for link in links:
                # Convert relative URLs to absolute
                absolute_url = urljoin(url, link)
                
                # Parse the URL
                parsed_url = urlparse(absolute_url)

                # Normalize scheme and host for comparison
                link_scheme = parsed_url.scheme or input_scheme
                link_host = normalize_host(parsed_url.netloc)
                
                # Treat same normalized host as same site and restrict to http/https
                if link_host == input_host and link_scheme in ("http", "https"):
                    # Check if URL is analyzable (not a file)
                    if not is_analyzable_url(absolute_url):
                        non_analyzable += 1
                        continue
                    
                    # Remove tracking parameters
                    clean_url = remove_tracking_params(absolute_url)
                    if clean_url != absolute_url:
                        tracking_stripped += 1
                    
                    # Normalize URL (remove trailing slashes)
                    normalized_url = normalize_url(clean_url)
                    
                    unique_urls.add(normalized_url)
                else:
                    # Count reasons for filtering out
                    if link_scheme not in ("http", "https"):
                        non_http += 1
                    elif link_host != input_host:
                        other_domain += 1
                    else:
                        filtered_out += 1
            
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
        
        finally:
            await browser.close()
    
    # Convert set to sorted list
    url_list = sorted(list(unique_urls))

    elapsed_ms = int((time.time() - start) * 1000)
    logger.info(
        "Crawler: URL discovery completed crawl_url=%s unique_urls=%s elapsed_ms=%s "
        "filtered_non_http=%s filtered_other_domain=%s filtered_non_analyzable=%s tracking_params_stripped=%s",
        url,
        len(url_list),
        elapsed_ms,
        non_http,
        other_domain,
        non_analyzable,
        tracking_stripped,
    )
    if audit_logger:
        audit_logger.info(
            "Crawler: URL discovery completed",
            {
                "event": "crawler_done",
                "crawl_url": url,
                "unique_urls": len(url_list),
                "filtered": {
                    "non_http": non_http,
                    "other_domain": other_domain,
                    "non_analyzable": non_analyzable,
                    "tracking_params_stripped": tracking_stripped,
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