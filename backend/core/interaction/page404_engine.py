"""
404 Landing Page Finder with Multi-Analytics Validation
Automatically finds 404 landing pages by appending junk characters to domain URLs
and validates tracking using the active audit mode: Adobe Analytics, GTM/GA4, or AEP Web SDK.
"""
import asyncio
import logging
from typing import Dict, List, Optional, Any
from urllib.parse import urlparse, parse_qs, urljoin
from datetime import datetime
from models.base import utc_now
from playwright.async_api import async_playwright, BrowserContext, Page



MSG_N_404_LANDING_PAGE_FOUND_ADOBE_ANALYTICS_NOT_IMPLEMENTED = "404 Landing Page Found, Adobe Analytics not implemented."

# Normalized audit_mode values from audit engines
_PAGE404_AUDIT_MODES = frozenset({"adobe", "gtm", "aep"})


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
    
    async def find_404_page(self, base_url: str, audit_mode: str = "adobe") -> Dict[str, Any]:
        """
        Find and validate 404 landing page by testing with junk URL.
        
        audit_mode: "adobe" (AppMeasurement + pageType), "gtm" (GTM/GA4 on error flow), or "aep" (Web SDK).
        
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
                    http_status=response.status if response else None,
                    audit_mode=audit_mode,
                )
                
                await browser.close()
                return result
                
            except Exception as e:
                self.logger.error(f"Error: {str(e)}")
                await browser.close()
                mode = (audit_mode or "adobe").strip().lower()
                if mode not in _PAGE404_AUDIT_MODES:
                    mode = "adobe"
                return {
                    'base_url': base_url,
                    'error': str(e),
                    'timestamp': utc_now().isoformat(),
                    'audit_mode': mode,
                    'validation': {
                        'status': 'unknown',
                        'message': f'404 analysis failed: {e}',
                    },
                }
    
    def _base_result(
        self,
        base_url: str,
        junk_url: str,
        http_status: Optional[int],
    ) -> Dict[str, Any]:
        return {
            'base_url': base_url,
            'junk_url': junk_url,
            'timestamp': utc_now().isoformat(),
            'http_status': http_status,
            'has_landing_page': False,
            'analytics_detected': {
                'adobe': False,
                'web_sdk': False,
                'google_analytics': False,
            },
            'pageType': None,
            'validation': {},
        }

    def _analyze_results(
        self,
        base_url: str,
        junk_url: str,
        adobe_requests: List[Dict],
        web_sdk_requests: List[Dict],
        ga_gtm_requests: List[Dict],
        http_status: Optional[int],
        audit_mode: str = "adobe",
    ) -> Dict[str, Any]:
        """
        Analyze network results using audit_mode-specific pass/fail rules.
        """
        mode = (audit_mode or "adobe").strip().lower()
        if mode not in _PAGE404_AUDIT_MODES:
            mode = "adobe"

        if mode == "gtm":
            result = self._analyze_results_gtm(
                base_url, junk_url, adobe_requests, web_sdk_requests, ga_gtm_requests, http_status
            )
        elif mode == "aep":
            result = self._analyze_results_aep(
                base_url, junk_url, adobe_requests, web_sdk_requests, ga_gtm_requests, http_status
            )
        else:
            result = self._analyze_results_adobe(
                base_url, junk_url, adobe_requests, web_sdk_requests, ga_gtm_requests, http_status
            )
        result["audit_mode"] = mode
        return result

    def _analyze_results_adobe(
        self,
        base_url: str,
        junk_url: str,
        adobe_requests: List[Dict],
        web_sdk_requests: List[Dict],
        ga_gtm_requests: List[Dict],
        http_status: Optional[int],
    ) -> Dict[str, Any]:
        """
        Adobe Analytics priority:
        1. Adobe Analytics → validate pageType
        2. Web SDK → FAIL (classic AA expected)
        3. GA/GTM → FAIL
        4. HTTP 200, no analytics → FAIL
        5. HTTP 404 → no soft landing page
        """
        result = self._base_result(base_url, junk_url, http_status)

        if adobe_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['adobe'] = True

            pageType_found = False
            pageType_value = None

            for req in adobe_requests:
                if req.get('pageType'):
                    pageType_found = True
                    pageType_value = req['pageType']
                    result['pageType'] = pageType_value
                    break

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

        if web_sdk_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['web_sdk'] = True
            result['validation'] = {
                'status': 'web_sdk_detected',
                'message': MSG_N_404_LANDING_PAGE_FOUND_ADOBE_ANALYTICS_NOT_IMPLEMENTED
            }
            return result

        if ga_gtm_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['google_analytics'] = True
            result['validation'] = {
                'status': 'google_analytics_detected',
                'message': MSG_N_404_LANDING_PAGE_FOUND_ADOBE_ANALYTICS_NOT_IMPLEMENTED
            }
            return result

        if http_status == 200:
            result['has_landing_page'] = True
            result['validation'] = {
                'status': 'landing_page_no_analytics',
                'message': MSG_N_404_LANDING_PAGE_FOUND_ADOBE_ANALYTICS_NOT_IMPLEMENTED
            }
            return result

        if http_status == 404:
            result['has_landing_page'] = False
            result['validation'] = {
                'status': 'no_landing_page',
                'message': 'No 404 Landing Page found.'
            }
            return result

        result['validation'] = {
            'status': 'unknown',
            'message': 'No 404 Landing Page found.'
        }
        return result

    def _analyze_results_gtm(
        self,
        base_url: str,
        junk_url: str,
        adobe_requests: List[Dict],
        web_sdk_requests: List[Dict],
        ga_gtm_requests: List[Dict],
        http_status: Optional[int],
    ) -> Dict[str, Any]:
        """
        GTM/GA4 priority: treat GA/GTM hits on the error flow as success.
        """
        result = self._base_result(base_url, junk_url, http_status)

        if ga_gtm_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['google_analytics'] = True
            result['validation'] = {
                'status': 'correct',
                'message': '404 landing page found; GTM and/or GA4 network activity detected on the error flow.'
            }
            return result

        if adobe_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['adobe'] = True
            result['validation'] = {
                'status': 'gtm_expected_adobe_only',
                'message': '404 landing page found; GTM/GA4 not detected (Adobe Analytics beacons only).'
            }
            return result

        if web_sdk_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['web_sdk'] = True
            result['validation'] = {
                'status': 'gtm_expected_websdk_only',
                'message': '404 landing page found; GTM/GA4 not detected (Adobe Experience Platform Web SDK only).'
            }
            return result

        if http_status == 200:
            result['has_landing_page'] = True
            result['validation'] = {
                'status': 'landing_page_no_analytics',
                'message': '404 landing page found; no GTM or GA4 network activity detected on the error flow.'
            }
            return result

        if http_status == 404:
            result['has_landing_page'] = False
            result['validation'] = {
                'status': 'no_landing_page',
                'message': 'No soft 404 landing page found (hard 404 response).'
            }
            return result

        result['validation'] = {
            'status': 'unknown',
            'message': 'Could not confirm a 404 landing page or GTM/GA4 activity.'
        }
        return result

    def _analyze_results_aep(
        self,
        base_url: str,
        junk_url: str,
        adobe_requests: List[Dict],
        web_sdk_requests: List[Dict],
        ga_gtm_requests: List[Dict],
        http_status: Optional[int],
    ) -> Dict[str, Any]:
        """
        AEP Web SDK priority: Edge / interact requests on the error flow count as success.
        """
        result = self._base_result(base_url, junk_url, http_status)

        if web_sdk_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['web_sdk'] = True
            result['validation'] = {
                'status': 'correct',
                'message': '404 landing page found; AEP Web SDK (Edge) network activity detected on the error flow.'
            }
            return result

        if adobe_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['adobe'] = True
            result['validation'] = {
                'status': 'aep_expected_classic_adobe',
                'message': '404 landing page found; AEP Web SDK not detected (classic Adobe Analytics /b/ss/ only).'
            }
            return result

        if ga_gtm_requests:
            result['has_landing_page'] = True
            result['analytics_detected']['google_analytics'] = True
            result['validation'] = {
                'status': 'aep_expected_ga_only',
                'message': '404 landing page found; AEP Web SDK not detected (Google Analytics/GTM only).'
            }
            return result

        if http_status == 200:
            result['has_landing_page'] = True
            result['validation'] = {
                'status': 'landing_page_no_analytics',
                'message': '404 landing page found; no AEP Web SDK or other analytics network activity detected.'
            }
            return result

        if http_status == 404:
            result['has_landing_page'] = False
            result['validation'] = {
                'status': 'no_landing_page',
                'message': 'No soft 404 landing page found (hard 404 response).'
            }
            return result

        result['validation'] = {
            'status': 'unknown',
            'message': 'Could not confirm a 404 landing page or AEP Web SDK activity.'
        }
        return result
    
# ============================================================================
# INTEGRATION FUNCTION FOR AUDIT ENGINE
# ============================================================================
async def run_404_tracking_analysis(
    base_url: str,
    audit_logger=None,
    audit_mode: str = "adobe",
) -> Optional[Dict[str, Any]]:
    """
    Run 404 tracking analysis and return scenario result for audit system integration.
    
    Args:
        base_url: Base URL to test for 404 error page tagging
        audit_logger: Optional logger instance for audit logging
        audit_mode: "adobe" | "gtm" | "aep" — controls which stack counts as PASS/FAIL copy.
        
    Returns:
        Dict containing scenario data in audit system format, or None if error
    """
    try:
        mode = (audit_mode or "adobe").strip().lower()
        if mode not in _PAGE404_AUDIT_MODES:
            mode = "adobe"

        if audit_logger:
            audit_logger.info(
                f"Starting 404 error page tagging analysis for {base_url} (mode={mode})"
            )
            audit_logger.info(
                "404 analysis: preparing junk URL navigation",
                {
                    "event": "page404_start",
                    "base_url": base_url,
                    "audit_mode": mode,
                },
            )
        
        finder = FourOhFourFinder()
        result = await finder.find_404_page(base_url, audit_mode=mode)
        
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
                    "audit_mode": result.get("audit_mode"),
                },
            )
        
        return scenario
        
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"404 tracking analysis failed: {e}")
        return None


def _scenario_status_for_validation(status: str) -> str:
    """Map engine validation status to PASS / FAIL."""
    if status == "correct":
        return "PASS"
    if status in (
        "incorrect_value",
        "missing_pageType",
        "web_sdk_detected",
        "google_analytics_detected",
        "no_landing_page",
        "unknown",
        "landing_page_no_analytics",
        "gtm_expected_adobe_only",
        "gtm_expected_websdk_only",
        "aep_expected_classic_adobe",
        "aep_expected_ga_only",
    ):
        return "FAIL"
    return "FAIL"


def _build_evidence(result: Dict[str, Any]) -> List[str]:
    evidence: List[str] = []
    evidence.append(f"HTTP Status: {result.get('http_status', 'N/A')}")
    evidence.append(f"Has Landing Page: {result.get('has_landing_page', False)}")

    audit_mode = result.get("audit_mode", "adobe")
    ad = result.get("analytics_detected") or {}

    if audit_mode == "gtm":
        if ad.get("google_analytics"):
            evidence.append("GTM/GA4: Detected on error-page navigation")
        elif ad.get("adobe"):
            evidence.append("Adobe Analytics: Detected (GTM/GA4 not detected on this flow)")
        elif ad.get("web_sdk"):
            evidence.append("AEP Web SDK: Detected (GTM/GA4 not detected on this flow)")
        else:
            evidence.append("GTM/GA4: Not detected on this flow")
        return evidence

    if audit_mode == "aep":
        if ad.get("web_sdk"):
            evidence.append("AEP Web SDK: Detected on error-page navigation")
        elif ad.get("adobe"):
            evidence.append("Adobe Analytics (/b/ss/): Detected (AEP Web SDK not detected on this flow)")
        elif ad.get("google_analytics"):
            evidence.append("Google Analytics/GTM: Detected (AEP Web SDK not detected on this flow)")
        else:
            evidence.append("AEP Web SDK: Not detected on this flow")
        return evidence

    # adobe (default)
    if ad.get("adobe"):
        evidence.append("Adobe Analytics: Detected")
        page_type = result.get("pageType")
        if page_type:
            evidence.append(f"PageType Value: {page_type}")
        else:
            evidence.append("PageType Value: Missing")
    elif ad.get("web_sdk"):
        evidence.append("Adobe Web SDK: Detected (Adobe Analytics not implemented)")
    elif ad.get("google_analytics"):
        evidence.append("Google Analytics/GTM: Detected (Adobe Analytics not implemented)")
    else:
        evidence.append("Adobe Analytics: Not detected")

    return evidence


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
    scenario_status = _scenario_status_for_validation(status)
    evidence = _build_evidence(result)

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
    audit_mode = result.get('audit_mode', 'adobe')

    if status == 'correct':
        if audit_mode == 'gtm':
            return (
                "GTM/GA4 appears to fire on the error-page flow. Confirm in Tag Assistant or "
                "DebugView that page views or events on the 404 template match your spec."
            )
        if audit_mode == 'aep':
            return (
                "AEP Web SDK traffic appears on the error-page flow. Validate error-page rules "
                "and datastream mapping in Experience Platform."
            )
        return "404 error page tagging is correctly implemented with pageType='errorPage'."

    if status == 'incorrect_value':
        page_type = result.get('pageType', 'N/A')
        return (
            f"404 error page exists but pageType parameter has incorrect value '{page_type}'. "
            "Update pageType to 'errorPage'."
        )
    if status == 'missing_pageType':
        return (
            "404 error page exists but pageType parameter is missing. "
            "Add pageType='errorPage' to Adobe Analytics tracking."
        )
    if status == 'no_landing_page':
        if audit_mode == 'gtm':
            return (
                "No soft 404 experience detected. Add a user-friendly 404 page and ensure "
                "GTM/GA4 loads on that template so error traffic is measurable."
            )
        if audit_mode == 'aep':
            return (
                "No soft 404 experience detected. Add a user-friendly 404 page and ensure "
                "the AEP Web SDK loads on that template."
            )
        return (
            "No 404 landing page found. Create a custom 404 error page and implement proper "
            "Adobe Analytics tracking with pageType='errorPage'."
        )
    if status == 'web_sdk_detected':
        return "404 error page exists but using Adobe Web SDK instead of Adobe Analytics."
    if status == 'google_analytics_detected':
        return "404 error page exists but using Google Analytics instead of Adobe Analytics."
    if status == 'landing_page_no_analytics':
        if audit_mode == 'gtm':
            return (
                "404-style URL returned HTTP 200 but no GTM/GA4 requests were captured. "
                "Ensure the container loads on the error template and consent allows tags to fire."
            )
        if audit_mode == 'aep':
            return (
                "404-style URL returned HTTP 200 but no AEP Web SDK requests were captured. "
                "Ensure the alloy/embed loads on the error template and consent allows the SDK."
            )
        return (
            "404 error page exists but no analytics tracking detected. "
            "Implement Adobe Analytics tracking with pageType='errorPage'."
        )
    if status == 'gtm_expected_adobe_only':
        return (
            "This audit expects GTM/GA4. Only Adobe Analytics beacons were seen on the error flow—"
            "deploy or fire your Google container/GA4 tags on the 404 template."
        )
    if status == 'gtm_expected_websdk_only':
        return (
            "This audit expects GTM/GA4. Only AEP Web SDK calls were seen—add GTM/GA4 on the 404 "
            "template if Google is your stack for this property."
        )
    if status == 'aep_expected_classic_adobe':
        return (
            "This audit expects AEP Web SDK. Only classic Adobe Analytics (/b/ss/) was detected—"
            "migrate or add the Web SDK on the 404 template per your AEP setup."
        )
    if status == 'aep_expected_ga_only':
        return (
            "This audit expects AEP Web SDK. Only Google Analytics/GTM was detected on the error flow—"
            "install and fire the Web SDK on the 404 template if AEP is required."
        )

    if audit_mode == 'gtm':
        return (
            "Unable to determine 404 / GTM/GA4 status automatically. "
            "Verify the junk URL path manually in the browser and Tag Assistant."
        )
    if audit_mode == 'aep':
        return (
            "Unable to determine 404 / AEP Web SDK status automatically. "
            "Verify the junk URL path manually and Adobe Experience Platform Debugger."
        )
    return (
        "Unable to determine 404 error page tagging status. Please verify manually and ensure "
        "pageType='errorPage' is set for 404 pages."
    )


# Note: This module is integrated into the audit system.
# Use run_404_tracking_analysis() function for integration with the audit engine.
# The main() function has been removed as user input is not needed for application use.