import asyncio
from playwright.async_api import async_playwright
from urllib.parse import urljoin, urlparse
import sys
import json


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

async def crawl_page(url):
    """
    Crawls a single page and extracts all same-domain URLs.
    
    Args:
        url: The URL to crawl
        
    Returns:
        List of unique URLs found on the page
    """
    # Parse the input URL to get the domain
    parsed_input = urlparse(url)
    input_host = normalize_host(parsed_input.netloc)
    input_scheme = parsed_input.scheme or "https"
    
    # Set to store unique URLs
    unique_urls = set()
    
    async with async_playwright() as p:
        # Launch browser
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        try:
            print(f"Crawling: {url}")
            print("-" * 80)
            
            # Navigate to the page
            await page.goto(url, wait_until="networkidle", timeout=30000)
            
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
                        continue
                    
                    # Remove tracking parameters
                    clean_url = remove_tracking_params(absolute_url)
                    
                    # Normalize URL (remove trailing slashes)
                    normalized_url = normalize_url(clean_url)
                    
                    unique_urls.add(normalized_url)
            
        except Exception as e:
            print(f"Error crawling page: {str(e)}")
        
        finally:
            await browser.close()
    
    # Convert set to sorted list
    url_list = sorted(list(unique_urls))
    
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
    print(f"\n✓ Successfully crawled {len(url_list)} unique URLs")

if __name__ == "__main__":
    main()