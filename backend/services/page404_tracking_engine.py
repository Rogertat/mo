"""
404 Landing Page Finder with Multi-Analytics Validation
Automatically finds 404 landing pages by appending junk characters to domain URLs
and validates Adobe Analytics, Web SDK, and Google Analytics tracking.
"""
import asyncio
import logging
from typing import Dict, List, Optional, Any
from urllib.parse import urlparse, parse_qs, urljoin
from datetime import datetime
from playwright.async_api import async_playwright, BrowserContext, Page


class FourOhFourFinder:
    """Find 404 landing pages and validate analytics tracking."""
    
    # Fixed junk string to append to URLs
    JUNK_STRING = "xyz404test%20notfound%20check123"
    
    def __init__(self):
        logging.basicConfig(
            level=logging.WARNING,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
    
    def _normalize_url(self, url: str) -> str:
        """Ensure URL has protocol and ends with /"""
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        
        parsed = urlparse(url)
        if not parsed.path or parsed.path == '/':
            return url if url.endswith('/') else url + '/'
        return url
    
    def _construct_junk_url(self, base_url: str) -> str:
        """Construct URL with junk characters appended."""
        base_url = self._normalize_url(base_url)
        return urljoin(base_url, self.JUNK_STRING)
    
    async def find_404_page(self, base_url: str) -> Dict[str, Any]:
        """
        Find and validate 404 landing page by testing with junk URL.
        
        Process:
        1. Load base domain URL first
        2. Start network monitoring (Adobe, Web SDK, GA/GTM)
        3. Navigate to junk URL
        4. Wait 3 seconds and capture network calls
        5. Analyze results
        """
        async with async_playwright() as p:
            # Launch browser
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    '--ignore-certificate-errors',
                    '--disable-web-security',
                ]
            )
            
            context = await browser.new_context(
                ignore_https_errors=True,
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                viewport={'width': 1920, 'height': 1080}
            )
            
            page = await context.new_page()
            
            try:
                # Normalize and construct URLs
                base_url = self._normalize_url(base_url)
                junk_url = self._construct_junk_url(base_url)
                
                # Step 1: Load base domain first to initialize tracking
                page.set_default_timeout(60000)
                await page.goto(base_url, wait_until="domcontentloaded")
                await asyncio.sleep(2)
                
                # Step 2: Start network monitoring
                adobe_requests = []
                web_sdk_requests = []
                ga_gtm_requests = []
                status_404_responses = []
                
                async def capture_request(request):
                    url_str = request.url
                    
                    # Adobe Analytics detection
                    if '/b/ss/' in url_str:
                        parsed_url = urlparse(url_str)
                        params = parse_qs(parsed_url.query)
                        
                        adobe_requests.append({
                            'url': url_str,
                            'pageType': params.get('pageType', [None])[0],
                            'pageName': params.get('pageName', params.get('gn', [None]))[0],
                        })
                    
                    # Web SDK detection: /interact or /ee (no Edge host)
                    if any(pattern in url_str for pattern in ['/ee/', '/ee', '/interact']):
                        web_sdk_requests.append({
                            'url': url_str,
                            'type': 'web_sdk'
                        })
                    
                    # Google Analytics/GTM detection
                    if any(pattern in url_str for pattern in ['/collect', '/g/collect', 'google-analytics.com', 'googletagmanager.com']):
                        ga_gtm_requests.append({
                            'url': url_str,
                            'type': 'google_analytics'
                        })
                
                async def capture_response(response):
                    if response.status == 404:
                        status_404_responses.append({
                            'url': response.url,
                            'status': response.status
                        })
                
                page.on("request", capture_request)
                page.on("response", capture_response)
                
                # Step 3: Navigate to junk URL
                response = await page.goto(junk_url, wait_until="domcontentloaded")
                
                # Try to accept cookies silently
                try:
                    cookie_selectors = [
                        'button:has-text("Accept")',
                        'button:has-text("Accept all")',
                        '[id*="accept"]'
                    ]
                    for selector in cookie_selectors:
                        try:
                            button = page.locator(selector).first
                            if await button.is_visible(timeout=1000):
                                await button.click()
                                await asyncio.sleep(1)
                                break
                        except Exception as e:
                            # Continue trying other selectors if this one fails
                            continue
                except Exception as e:
                    # Silently continue if cookie consent handling fails
                    pass
                
                # Step 4: Wait 3 seconds and capture network calls
                await asyncio.sleep(3)
                
                # Analyze results
                result = self._analyze_results(
                    base_url=base_url,
                    junk_url=junk_url,
                    adobe_requests=adobe_requests,
                    web_sdk_requests=web_sdk_requests,
                    ga_gtm_requests=ga_gtm_requests,
                    http_status=response.status if response else None
                )
                
                await browser.close()
                return result
                
            except Exception as e:
                self.logger.error(f"Error: {str(e)}")
                await browser.close()
                return {
                    'base_url': base_url,
                    'error': str(e),
                    'timestamp': datetime.now().isoformat()
                }
    
    def _analyze_results(
        self,
        base_url: str,
        junk_url: str,
        adobe_requests: List[Dict],
        web_sdk_requests: List[Dict],
        ga_gtm_requests: List[Dict],
        http_status: Optional[int]
    ) -> Dict[str, Any]:
        """
        Analyze network results to determine 404 landing page status.
        
        Priority Logic:
        1. Adobe Analytics detected → Landing page exists (validate tagging)
        2. Web SDK detected → Landing page exists (no pageType validation)
        3. Google Analytics/GTM detected → Landing page exists
        4. No analytics + HTTP 200 → Landing page exists, no analytics
        5. No analytics + HTTP 404 → No landing page exists
        """
        result = {
            'base_url': base_url,
            'junk_url': junk_url,
            'timestamp': datetime.now().isoformat(),
            'http_status': http_status,
            'has_landing_page': False,
            'analytics_detected': {
                'adobe': False,
                'web_sdk': False,
                'google_analytics': False
            },
            'pageType': None,
            'validation': {}
        }
        
        # PRIORITY 1: Adobe Analytics detected
        if adobe_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['adobe'] = True
            
            # Check pageType parameter
            pageType_found = False
            pageType_value = None
            
            for req in adobe_requests:
                if req.get('pageType'):
                    pageType_found = True
                    pageType_value = req['pageType']
                    result['pageType'] = pageType_value
                    break
            
            # Validate pageType
            if pageType_value == 'errorPage':
                result['validation'] = {
                    'status': 'correct',
                    'message': '404 Landing Page Found, correct pageType tracking implemented.'
                }
            elif pageType_found:
                result['validation'] = {
                    'status': 'incorrect_value',
                    'message': '404 Landing Page Found, incorrect pageType tracking.'
                }
            else:
                result['validation'] = {
                    'status': 'missing_pageType',
                    'message': '404 Landing Page Found, incorrect pageType tracking.'
                }
            
            return result
        
        # PRIORITY 2: Web SDK detected
        if web_sdk_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['web_sdk'] = True
            result['validation'] = {
                'status': 'web_sdk_detected',
                'message': '404 Landing Page Found, Adobe Analytics not implemented.'
            }
            return result
        
        # PRIORITY 3: Google Analytics/GTM detected
        if ga_gtm_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['google_analytics'] = True
            result['validation'] = {
                'status': 'google_analytics_detected',
                'message': '404 Landing Page Found, Adobe Analytics not implemented.'
            }
            return result
        
        # PRIORITY 4: No analytics + HTTP 200
        if http_status == 200:
            result['has_landing_page'] = True
            result['validation'] = {
                'status': 'landing_page_no_analytics',
                'message': '404 Landing Page Found, Adobe Analytics not implemented.'
            }
            return result
        
        # PRIORITY 5: No analytics + HTTP 404
        if http_status == 404:
            result['has_landing_page'] = False
            result['validation'] = {
                'status': 'no_landing_page',
                'message': 'No 404 Landing Page found.'
            }
            return result
        
        # Fallback for other status codes
        result['validation'] = {
            'status': 'unknown',
            'message': 'No 404 Landing Page found.'
        }
        return result
    
# ============================================================================
# INTEGRATION FUNCTION FOR AUDIT ENGINE
# ============================================================================
async def run_404_tracking_analysis(base_url: str, audit_logger=None) -> Optional[Dict[str, Any]]:
    """
    Run 404 tracking analysis and return scenario result for audit system integration.
    
    Args:
        base_url: Base URL to test for 404 error page tagging
        audit_logger: Optional logger instance for audit logging
        
    Returns:
        Dict containing scenario data in audit system format, or None if error
    """
    try:
        if audit_logger:
            audit_logger.info(f"Starting 404 error page tagging analysis for {base_url}")
            audit_logger.info(
                "404 analysis: preparing junk URL navigation",
                {
                    "event": "page404_start",
                    "base_url": base_url,
                },
            )
        
        finder = FourOhFourFinder()
        result = await finder.find_404_page(base_url)
        
        # Convert result to scenario format
        scenario = _convert_to_scenario(result)
        
        if audit_logger:
            validation = result.get('validation', {})
            audit_logger.info(f"404 tracking analysis completed: {validation.get('message', 'Unknown')}")
            audit_logger.info(
                "404 analysis: completed",
                {
                    "event": "page404_done",
                    "base_url": base_url,
                    "http_status": result.get("http_status"),
                    "has_landing_page": result.get("has_landing_page"),
                    "analytics_detected": result.get("analytics_detected"),
                    "validation_status": (result.get("validation") or {}).get("status"),
                },
            )
        
        return scenario
        
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"404 tracking analysis failed: {e}")
        return None


def _convert_to_scenario(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert 404 tracking result to audit scenario format.
    
    Args:
        result: Result dictionary from FourOhFourFinder.find_404_page()
        
    Returns:
        Dict containing scenario data compatible with audit system
    """
    validation = result.get('validation', {})
    status = validation.get('status', 'unknown')
    
    # Map validation status to scenario status
    scenario_status = 'PASS'
    if status == 'incorrect_value' or status == 'missing_pageType':
        scenario_status = 'FAIL'
    elif status == 'web_sdk_detected' or status == 'google_analytics_detected':
        scenario_status = 'WARN'  # Not using Adobe Analytics
    elif status == 'no_landing_page' or status == 'unknown':
        scenario_status = 'FAIL'
    elif status == 'landing_page_no_analytics':
        scenario_status = 'WARN'  # Landing page exists but no analytics
    elif status == 'correct':
        scenario_status = 'PASS'
    else:
        scenario_status = 'FAIL'  # Default to FAIL for unknown statuses
    
    # Build evidence array
    evidence = []
    evidence.append(f"HTTP Status: {result.get('http_status', 'N/A')}")
    evidence.append(f"Has Landing Page: {result.get('has_landing_page', False)}")
    
    analytics_detected = result.get('analytics_detected', {})
    if analytics_detected.get('adobe', False):
        evidence.append("Adobe Analytics: Detected")
        pageType = result.get('pageType')
        if pageType:
            evidence.append(f"PageType Value: {pageType}")
        else:
            evidence.append("PageType Value: Missing")
    elif analytics_detected.get('web_sdk', False):
        evidence.append("Adobe Web SDK: Detected (Adobe Analytics not implemented)")
    elif analytics_detected.get('google_analytics', False):
        evidence.append("Google Analytics: Detected (Adobe Analytics not implemented)")
    else:
        evidence.append("Adobe Analytics: Not detected")
    
    # Create scenario data
    scenario = {
        'scenario_id': 'page404_error_tagging',
        'scenario_title': '404 Error Page Tagging',
        'status': scenario_status,
        'evidence': evidence,
        'details': validation.get('message', 'No message available'),
        'recommendation': _generate_recommendation(result),
        'source_url': result.get('base_url')  # Map to base URL only
    }
    
    return scenario


def _generate_recommendation(result: Dict[str, Any]) -> str:
    """
    Generate recommendation based on 404 tracking result.
    
    Args:
        result: Result dictionary from FourOhFourFinder.find_404_page()
        
    Returns:
        Recommendation string for the user
    """
    validation = result.get('validation', {})
    status = validation.get('status', 'unknown')
    
    if status == 'correct':
        return "404 error page tagging is correctly implemented with pageType='errorPage'."
    elif status == 'incorrect_value':
        pageType = result.get('pageType', 'N/A')
        return f"404 error page exists but pageType parameter has incorrect value '{pageType}'. Update pageType to 'errorPage'."
    elif status == 'missing_pageType':
        return "404 error page exists but pageType parameter is missing. Add pageType='errorPage' to Adobe Analytics tracking."
    elif status == 'no_landing_page':
        return "No 404 landing page found. Create a custom 404 error page and implement proper Adobe Analytics tracking with pageType='errorPage'."
    elif status == 'web_sdk_detected':
        return "404 error page exists but using Adobe Web SDK instead of Adobe Analytics."
    elif status == 'google_analytics_detected':
        return "404 error page exists but using Google Analytics instead of Adobe Analytics."
    elif status == 'landing_page_no_analytics':
        return "404 error page exists but no analytics tracking detected. Implement Adobe Analytics tracking with pageType='errorPage'."
    else:
        return "Unable to determine 404 error page tagging status. Please verify manually and ensure pageType='errorPage' is set for 404 pages."


# Note: This module is integrated into the audit system.
# Use run_404_tracking_analysis() function for integration with the audit engine.
# The main() function has been removed as user input is not needed for application use.