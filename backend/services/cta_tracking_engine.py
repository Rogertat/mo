import asyncio
import json
from playwright.async_api import async_playwright
import re
import random
from urllib.parse import urlparse, parse_qs, unquote
from dataclasses import dataclass
from typing import Optional, List, Dict, Any, Tuple
import time
import logging
import os

logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================
NUM_WORKERS = 2  # Number of parallel browser instances
MAX_ITERATIONS = 4  # Total iterations to distribute across workers

# ============================================================================
# DATA STRUCTURES
# ============================================================================
@dataclass
class WorkerResult:
    """Result from a single worker"""
    worker_id: int
    iteration: int
    success: bool
    button_info: str
    tracking_calls: int
    has_link_tracking: bool
    link_type: Optional[str]
    error: Optional[str]
    navigation_occurred: bool
    popup_detected: bool
    timeout_occurred: bool

@dataclass
class AggregatedResults:
    """Final aggregated results"""
    total_iterations: int
    successful_interactions: int
    failed_interactions: int
    total_tracking_calls: int
    tracking_calls_with_link_params: int
    navigation_events: int
    popup_events: int
    timeout_events: int
    worker_results: List[WorkerResult]

# ============================================================================
# UTILITY FUNCTIONS (proxy loading, helpers)
# ============================================================================
def load_proxies(file_path: str) -> List[Dict[str, str]]:
    """
    Legacy loader: read proxies from a text file.

    Each line must be in the format: host:port:username:password
    """
    proxies: List[Dict[str, str]] = []
    try:
        with open(file_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(":")
                if len(parts) != 4:
                    logger.warning(
                        "Invalid proxy entry in %s (expected host:port:user:pass): %s",
                        file_path,
                        line,
                    )
                    continue
                host, port, user, pwd = parts
                proxy = {
                    "server": f"http://{host}:{port}",
                    "username": user,
                    "password": pwd,
                }
                proxies.append(proxy)
    except FileNotFoundError:
        print(f"Warning: Proxy file '{file_path}' not found. Running without proxy.")
    return proxies


def load_proxies_from_env() -> List[Dict[str, str]]:
    """
    Load Webshare proxies from the WEBSHARE_PROXIES environment variable.

    Expected format in .env:
      WEBSHARE_PROXIES=host:port:user:pass,host2:port2:user2:pass2,...
    """
    proxies: List[Dict[str, str]] = []
    raw = os.getenv("WEBSHARE_PROXIES", "")

    if not raw.strip():
        logger.info(
            "No WEBSHARE_PROXIES configured in environment; running without proxy."
        )
        return proxies

    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":")
        if len(parts) != 4:
            logger.warning(
                "Invalid proxy entry in WEBSHARE_PROXIES "
                "(expected host:port:user:pass): %s",
                entry,
            )
            continue

        host, port, user, pwd = parts
        proxy = {
            "server": f"http://{host}:{port}",
            "username": user,
            "password": pwd,
        }
        proxies.append(proxy)

    logger.info("Loaded %d proxies from WEBSHARE_PROXIES", len(proxies))
    return proxies

def check_link_tracking_in_payload(url):
    """Check if the URL contains link tracking parameters"""
    if 'lnk_o=' in url or 'pe=lnk_o' in url:
        return True, 'lnk_o (Custom Link)'
    elif 'lnk_d=' in url or 'pe=lnk_d' in url:
        return True, 'lnk_d (Download Link)'
    elif 'lnk_e=' in url or 'pe=lnk_e' in url:
        return True, 'lnk_e (Exit Link)'
    return False, None

async def is_menu_element(element):
    """Use regex patterns to detect if element is part of menu/navigation bar"""
    try:
        menu_patterns = [
            r'\bnav\b', r'\bnavbar\b', r'\bnavigation\b', r'\bmenu\b',
            r'\bmega-?menu\b', r'\bdropdown-?menu\b', r'\bsite-?menu\b',
            r'\bheader\b', r'\btop-?bar\b', r'\btop-?nav\b',
            r'\bmain-?nav\b', r'\bprimary-?nav\b', r'\bsecondary-?nav\b',
        ]
        
        menu_regex = re.compile('|'.join(menu_patterns), re.IGNORECASE)
        
        element_info = await element.evaluate("""
            (el) => {
                const className = el.className || '';
                const id = el.id || '';
                const ariaLabel = el.getAttribute('aria-label') || '';
                const dataAttrs = Array.from(el.attributes)
                    .filter(attr => attr.name.startsWith('data-'))
                    .map(attr => attr.value)
                    .join(' ');
                
                let parentClasses = '';
                let parentIds = '';
                let parentTags = '';
                let current = el.parentElement;
                let level = 0;
                
                while (current && level < 5) {
                    parentClasses += ' ' + (current.className || '');
                    parentIds += ' ' + (current.id || '');
                    parentTags += ' ' + current.tagName.toLowerCase();
                    current = current.parentElement;
                    level++;
                }
                
                const rect = el.getBoundingClientRect();
                const topPosition = rect.top + window.scrollY;
                
                return {
                    className: String(className),
                    id: String(id),
                    ariaLabel: String(ariaLabel),
                    dataAttrs: String(dataAttrs),
                    parentClasses: parentClasses,
                    parentIds: parentIds,
                    parentTags: parentTags,
                    topPosition: topPosition
                };
            }
        """)
        
        attributes_to_check = [
            element_info['className'], element_info['id'], element_info['ariaLabel'],
            element_info['dataAttrs'], element_info['parentClasses'], element_info['parentIds']
        ]
        
        for attr in attributes_to_check:
            if menu_regex.search(attr):
                if not re.search(r'\bfooter\b|\bbottom\b', attr, re.IGNORECASE):
                    return True
        
        parent_tags = element_info['parentTags'].lower()
        if 'header' in parent_tags or 'nav' in parent_tags:
            if 'footer' not in parent_tags:
                return True
        
        if element_info['topPosition'] < 120:
            combined_text = ' '.join(attributes_to_check).lower()
            if any(keyword in combined_text for keyword in ['nav', 'menu', 'header']):
                return True
        
        return False
    except Exception as e:
        logger.debug(f"Error checking if element is menu: {e}")
        return False

async def handle_cookie_consent(page):
    """Handle cookie consent popups"""
    try:
        cookie_selectors = [
            'button:has-text("Accept")', 'button:has-text("accept")',
            'button:has-text("Agree")', 'button:has-text("I agree")',
            'button:has-text("Allow")', '[id*="accept"]', '[class*="accept"]',
            '.cookie-accept', '#cookie-accept'
        ]
        
        for selector in cookie_selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=800):
                    await button.click()
                    await asyncio.sleep(2)
                    return True
            except Exception as e:
                logger.debug(f"Error clicking cookie consent button with selector {selector}: {e}")
                continue
    except Exception as e:
        logger.debug(f"Error handling cookie consent: {e}")
        pass
    return False

async def filter_clickable_elements(buttons):
    """Filter out non-clickable or truly empty decorative elements"""
    filtered = []
    
    for button in buttons:
        try:
            is_visible = await button.is_visible()
            is_enabled = await button.is_enabled()
            
            if not is_visible or not is_enabled:
                continue
            
            tag_name = await button.evaluate('el => el.tagName.toLowerCase()')
            inner_text = await button.inner_text()
            aria_label = await button.get_attribute('aria-label')
            title = await button.get_attribute('title')
            
            has_text = inner_text and inner_text.strip()
            has_aria = aria_label and aria_label.strip()
            has_title = title and title.strip()
            
            if tag_name in ['span', 'div']:
                if not (has_text or has_aria or has_title):
                    continue
            
            filtered.append(button)
        except Exception as e:
            logger.debug(f"Error filtering button element: {e}")
            # On error, include button anyway to avoid losing potentially valid buttons
            filtered.append(button)
    
    return filtered

async def filter_menu_elements(buttons, page):
    """Filter out menu/navigation bar elements"""
    non_menu_elements = []
    
    for button in buttons:
        is_menu = await is_menu_element(button)
        if not is_menu:
            non_menu_elements.append(button)
    
    return non_menu_elements

async def check_popup_exists(page):
    """Check if a popup/modal is currently visible"""
    try:
        popup_exists = await page.evaluate("""
            () => {
                const modals = document.querySelectorAll(
                    '[role="dialog"]:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '.modal:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '.popup:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '[class*="dialog"]:not([style*="display: none"]):not([style*="display:none"])'
                );
                for (let modal of modals) {
                    const style = window.getComputedStyle(modal);
                    if (style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0') {
                        return true;
                    }
                }
                return false;
            }
        """)
        return popup_exists
    except Exception as e:
        logger.debug(f"Error checking popup existence: {e}")
        return False

async def try_close_button(page):
    """Try clicking X/Close button"""
    close_selectors = [
        'button[aria-label*="close" i]', 'button[aria-label*="Close" i]',
        'button[title*="close" i]', 'button[title*="Close" i]',
        'button.close', '.modal-close', '.popup-close',
        '[class*="close-button"]', '[id*="close-button"]',
        'button:has-text("×")', 'button:has-text("✕")'
    ]
    
    for selector in close_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=400):
                await button.click(timeout=800)
                return True
        except Exception as e:
            logger.debug(f"Error clicking close button with selector {selector}: {e}")
            continue
    return False

async def try_escape_key(page):
    """Try pressing ESC key"""
    try:
        await page.keyboard.press('Escape')
        return True
    except Exception as e:
        logger.debug(f"Error pressing Escape key: {e}")
        return False

async def try_backdrop_click(page):
    """Try clicking backdrop/overlay"""
    try:
        backdrop_clicked = await page.evaluate("""
            () => {
                const backdrops = document.querySelectorAll(
                    '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                );
                for (let backdrop of backdrops) {
                    const style = window.getComputedStyle(backdrop);
                    if (style.display !== 'none' && style.visibility !== 'hidden') {
                        backdrop.click();
                        return true;
                    }
                }
                return false;
            }
        """)
        return backdrop_clicked
    except Exception as e:
        logger.debug(f"Error clicking backdrop: {e}")
        return False

async def try_cancel_button(page):
    """Try clicking cancel/no thanks buttons"""
    cancel_selectors = [
        'button:has-text("Cancel")', 'button:has-text("cancel")',
        'button:has-text("No thanks")', 'button:has-text("no thanks")',
        'button:has-text("Maybe later")', 'button:has-text("Skip")',
        'button:has-text("skip")', 'button:has-text("Close")', 'button:has-text("close")'
    ]
    
    for selector in cancel_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=400):
                await button.click(timeout=800)
                return True
        except Exception as e:
            logger.debug(f"Error clicking cancel button with selector {selector}: {e}")
            continue
    return False

async def try_js_removal(page):
    """Last resort: remove popup via JavaScript"""
    try:
        await page.evaluate("""
            () => {
                const modals = document.querySelectorAll(
                    '[role="dialog"], .modal, .popup, [class*="dialog"], [class*="modal"]'
                );
                modals.forEach(modal => modal.remove());
                
                const backdrops = document.querySelectorAll(
                    '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                );
                backdrops.forEach(backdrop => backdrop.remove());
                
                document.body.style.overflow = '';
                document.documentElement.style.overflow = '';
            }
        """)
        return True
    except Exception as e:
        logger.debug(f"Error removing popup via JavaScript: {e}")
        return False

async def escape_popup(page):
    """Try non-destructive methods to close popup"""
    escape_methods = [
        ("X/Close button", try_close_button),
        ("ESC key", try_escape_key),
        ("Backdrop click", try_backdrop_click),
        ("Cancel button", try_cancel_button),
        ("JS removal", try_js_removal)
    ]
    
    for method_name, method_func in escape_methods:
        try:
            success = await method_func(page)
            if success:
                await asyncio.sleep(0.8)
                popup_gone = not await check_popup_exists(page)
                if popup_gone:
                    return True, method_name
        except Exception as e:
            logger.debug(f"Error in escape method {method_name}: {e}")
            continue
    
    return False, None

async def handle_navigation_and_new_tabs(page, context, original_url):
    """Handle new tabs and navigation"""
    navigation_occurred = False
    
    try:
        all_pages = context.pages
        
        if len(all_pages) > 1:
            for p in all_pages:
                if p != page:
                    await p.close()
            navigation_occurred = True
        
        if page.url != original_url:
            await page.go_back(timeout=8000)
            await asyncio.sleep(2)
            navigation_occurred = True
    except Exception as e:
        logger.debug(f"Error handling navigation and new tabs: {e}")
        pass
    
    return navigation_occurred

async def get_comprehensive_button_info(button):
    """Get comprehensive information about a button element"""
    try:
        element_data = await button.evaluate("""
            (el) => {
                const info = {
                    tagName: el.tagName.toLowerCase(),
                    innerText: (el.innerText || '').trim().substring(0, 50),
                    innerHTML: (el.innerHTML || '').trim().substring(0, 100),
                    id: el.id || '',
                    className: el.className || '',
                    type: el.type || '',
                    value: el.value || '',
                    title: el.title || '',
                    ariaLabel: el.getAttribute('aria-label') || '',
                    ariaLabelledBy: el.getAttribute('aria-labelledby') || '',
                    role: el.getAttribute('role') || '',
                    href: el.href || '',
                    src: el.src || '',
                    alt: el.alt || '',
                    placeholder: el.placeholder || '',
                    name: el.name || ''
                };
                
                const computedStyle = window.getComputedStyle(el);
                info.isVisible = computedStyle.display !== 'none' && 
                               computedStyle.visibility !== 'hidden' && 
                               computedStyle.opacity !== '0';
                
                const rect = el.getBoundingClientRect();
                info.position = {
                    top: Math.round(rect.top),
                    left: Math.round(rect.left),
                    width: Math.round(rect.width),
                    height: Math.round(rect.height)
                };
                
                return info;
            }
        """)
        
        parts = []
        parts.append(f"<{element_data['tagName']}>")
        
        primary_id = ""
        if element_data['innerText']:
            primary_id = f'"{element_data["innerText"]}"'
        elif element_data['ariaLabel']:
            primary_id = f'[aria-label="{element_data["ariaLabel"]}"]'
        elif element_data['title']:
            primary_id = f'[title="{element_data["title"]}"]'
        elif element_data['value']:
            primary_id = f'[value="{element_data["value"]}"]'
        elif element_data['id']:
            primary_id = f'[id="{element_data["id"]}"]'
        elif element_data['className']:
            classes = element_data['className'].split()
            if classes:
                primary_id = f'[class="{classes[0]}"]'
        
        if primary_id:
            parts.append(primary_id)
        
        pos = element_data['position']
        parts.append(f"pos=({pos['left']},{pos['top']})")
        
        return " ".join(parts)
    except Exception as e:
        logger.debug(f"Error getting comprehensive button info: {e}")
        return "<unknown>"

# ============================================================================
# WORKER FUNCTION - Core Iteration Logic
# ============================================================================
async def worker(worker_id: int, work_queue: asyncio.Queue, result_queue: asyncio.Queue, 
                url: str, proxy: Optional[Dict]):
    """
    Worker that processes iterations from the work queue
    Each worker maintains its own browser context
    """
    async with async_playwright() as p:
        # Launch browser with proxy and SSL bypass
        launch_options = {
            'headless': True,
            'args': [
                '--ignore-certificate-errors',
                '--ignore-certificate-errors-spki-list',
                '--disable-web-security',
                '--disable-features=IsolateOrigins,site-per-process',
            ]
        }
        if proxy:
            launch_options['proxy'] = proxy
        
        browser = await p.chromium.launch(**launch_options)
        context = await browser.new_context(
            ignore_https_errors=True,
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        
        # Track network calls
        interaction_calls = []
        initial_load_complete = False
        
        async def handle_request(request):
            url_str = request.url
            if '/b/ss/' in url_str and initial_load_complete:
                interaction_calls.append(url_str)
        
        context.on("request", handle_request)
        page = await context.new_page()
        
        try:
            print(f"[Worker {worker_id}] Starting...")
            
            # Navigate to page (each worker does this independently)
            await page.goto(url, wait_until="domcontentloaded", timeout=90000)
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception as e:
                logger.debug(f"Error waiting for networkidle state: {e}")
                pass
            await asyncio.sleep(1.5)
            
            # Handle cookie consent
            await handle_cookie_consent(page)
            await asyncio.sleep(1.5)
            
            initial_load_complete = True
            
            # Get worker's copy of buttons
            buttons = await page.locator('button, a, [role="button"], input[type="button"], input[type="submit"]').all()
            buttons = await filter_clickable_elements(buttons)
            buttons = await filter_menu_elements(buttons, page)
            
            print(f"[Worker {worker_id}] Ready with {len(buttons)} buttons")
            
            tested_buttons = []
            
            # Process work items from queue
            while True:
                try:
                    iteration = await asyncio.wait_for(work_queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    break  # No more work
                
                print(f"[Worker {worker_id}] Processing iteration {iteration + 1}")
                
                # Select random untested button
                available_buttons = [b for b in buttons if b not in tested_buttons]
                if not available_buttons:
                    print(f"[Worker {worker_id}] No more untested buttons")
                    work_queue.task_done()
                    continue
                
                button = random.choice(available_buttons)
                tested_buttons.append(button)
                
                button_info = await get_comprehensive_button_info(button)
                print(f"[Worker {worker_id}] Iter {iteration + 1}: {button_info}")
                
                # Clear interaction tracker
                interaction_calls.clear()
                original_url = page.url
                
                # Perform click
                timeout_occurred = False
                navigation_occurred = False
                popup_detected = False
                error_msg = None
                
                try:
                    await button.scroll_into_view_if_needed()
                    await asyncio.sleep(0.4)
                    await button.click(timeout=4000)
                    await asyncio.sleep(3)
                    
                    # Handle navigation/new tabs
                    navigation_occurred = await handle_navigation_and_new_tabs(page, context, original_url)
                    
                    # Check for popup
                    popup_detected = await check_popup_exists(page)
                    
                    if popup_detected:
                        # Try popup buttons
                        popup_selectors = [
                            'button:has-text("Continue")', 'button:has-text("continue")',
                            'button:has-text("Proceed")', 'button:has-text("proceed")',
                            'button:has-text("Yes")', 'button:has-text("OK")'
                        ]
                        
                        for selector in popup_selectors:
                            try:
                                popup_button = page.locator(selector).first
                                if await popup_button.is_visible(timeout=800):
                                    await popup_button.click()
                                    await asyncio.sleep(1.5)
                                    break
                            except Exception as e:
                                logger.debug(f"Error clicking popup button with selector {selector}: {e}")
                                continue
                        
                        # If no tracking, try to escape popup
                        if len(interaction_calls) == 0:
                            escape_success, _ = await escape_popup(page)
                            await asyncio.sleep(3)
                    else:
                        try:
                            await page.wait_for_load_state("networkidle", timeout=8000)
                        except Exception as e:
                            logger.debug(f"Error waiting for networkidle state after popup: {e}")
                            pass
                        await asyncio.sleep(1.5)
                    
                except Exception as e:
                    error_msg = str(e)
                    if 'timeout' in error_msg.lower():
                        timeout_occurred = True
                
                # Check for link tracking
                has_link_tracking = False
                link_type = None
                if len(interaction_calls) > 0:
                    has_link_tracking, link_type = check_link_tracking_in_payload(interaction_calls[0])
                
                # Create result
                result = WorkerResult(
                    worker_id=worker_id,
                    iteration=iteration,
                    success=(len(interaction_calls) > 0),
                    button_info=button_info,
                    tracking_calls=len(interaction_calls),
                    has_link_tracking=has_link_tracking,
                    link_type=link_type,
                    error=error_msg,
                    navigation_occurred=navigation_occurred,
                    popup_detected=popup_detected,
                    timeout_occurred=timeout_occurred
                )
                
                await result_queue.put(result)
                
                print(f"[Worker {worker_id}] Iter {iteration + 1}: "
                      f"{'✓' if result.success else '✗'} "
                      f"Calls={result.tracking_calls} "
                      f"Link={'✓' if has_link_tracking else '✗'}")
                
                work_queue.task_done()
                await asyncio.sleep(0.5)
        
        except Exception as e:
            print(f"[Worker {worker_id}] Fatal error: {str(e)}")
        finally:
            await browser.close()
            print(f"[Worker {worker_id}] Finished")

# ============================================================================
# MAIN ORCHESTRATOR
# ============================================================================
async def run_parallel_analysis(url: str, proxies: List[Dict], audit_session_id: str = None):
    """
    Main orchestrator that spawns workers and collects results
    """
    print(f"\n{'='*80}")
    print(f"PARALLEL ANALYSIS - {NUM_WORKERS} Workers")
    print(f"URL: {url}")
    print(f"{'='*80}\n")
    
    # Check for cancellation before starting
    if audit_session_id:
        from .comprehensive_audit_service import ComprehensiveAuditService
        if ComprehensiveAuditService.is_audit_cancelled(audit_session_id):
            print(f"CTA analysis cancelled before starting: {audit_session_id}")
            return []
    
    # Create work queue with iterations 0-9
    work_queue = asyncio.Queue()
    for i in range(MAX_ITERATIONS):
        await work_queue.put(i)
    
    # Create result queue
    result_queue = asyncio.Queue()
    
    # Assign proxies to workers
    worker_proxies = []
    for i in range(NUM_WORKERS):
        if proxies:
            worker_proxies.append(random.choice(proxies))
        else:
            worker_proxies.append(None)
    
    # Launch workers
    start_time = time.time()
    
    worker_tasks = [
        asyncio.create_task(
            worker(i+1, work_queue, result_queue, url, worker_proxies[i])
        )
        for i in range(NUM_WORKERS)
    ]
    
    # Wait for all work to complete
    await work_queue.join()
    
    # Cancel workers (they'll finish current iteration and exit gracefully)
    for task in worker_tasks:
        task.cancel()
    
    await asyncio.gather(*worker_tasks, return_exceptions=True)
    
    elapsed_time = time.time() - start_time
    
    # Collect all results
    results = []
    while not result_queue.empty():
        results.append(await result_queue.get())
    
    # Sort results by iteration number
    results.sort(key=lambda r: r.iteration)
    
    # Aggregate statistics
    total_iterations = len(results)
    successful = sum(1 for r in results if r.success)
    failed = total_iterations - successful
    total_tracking_calls = sum(r.tracking_calls for r in results)
    tracking_with_link = sum(1 for r in results if r.has_link_tracking)
    navigation_events = sum(1 for r in results if r.navigation_occurred)
    popup_events = sum(1 for r in results if r.popup_detected)
    timeout_events = sum(1 for r in results if r.timeout_occurred)
    
    # Print detailed results
    print(f"\n{'='*80}")
    print(f"RESULTS - Completed in {elapsed_time:.2f}s")
    print(f"{'='*80}\n")
    
    print("Per-Iteration Results:")
    print(f"{'Iter':<6} {'Worker':<8} {'Status':<8} {'Calls':<7} {'Link':<6} {'Button Info':<50}")
    print(f"{'-'*80}")
    
    for r in results:
        status = "✓ PASS" if r.success else "✗ FAIL"
        link_status = "✓" if r.has_link_tracking else "✗"
        button_short = r.button_info[:45] + "..." if len(r.button_info) > 45 else r.button_info
        
        print(f"{r.iteration+1:<6} W{r.worker_id:<7} {status:<8} {r.tracking_calls:<7} "
              f"{link_status:<6} {button_short}")
    
    print(f"\n{'='*80}")
    print("FINAL SUMMARY")
    print(f"{'='*80}")
    print(f"Total iterations: {total_iterations}")
    print(f"Successful: {successful}")
    print(f"Failed: {failed}")
    print(f"Total tracking calls: {total_tracking_calls}")
    print(f"Calls with link tracking: {tracking_with_link}")
    print(f"Navigation events: {navigation_events}")
    print(f"Popup events: {popup_events}")
    print(f"Timeout events: {timeout_events}")
    print(f"Execution time: {elapsed_time:.2f}s")
    avg = (elapsed_time / total_iterations) if total_iterations > 0 else 0.0
    print(f"Average time per iteration: {avg:.2f}s")
    
    return AggregatedResults(
        total_iterations=total_iterations,
        successful_interactions=successful,
        failed_interactions=failed,
        total_tracking_calls=total_tracking_calls,
        tracking_calls_with_link_params=tracking_with_link,
        navigation_events=navigation_events,
        popup_events=popup_events,
        timeout_events=timeout_events,
        worker_results=results
    )

# ============================================================================
# INTEGRATION FUNCTION FOR AUDIT ENGINE
# ============================================================================
async def run_cta_tracking_analysis(
    url: str,
    audit_logger=None,
    audit_session_id: str = None,
    *,
    emit_interaction_scenarios_on_zero_success: bool = False,
) -> Dict[str, Any]:
    """
    Integration function for CTA tracking analysis
    Returns structured data compatible with audit engine
    """
    try:
        if audit_logger:
            audit_logger.info(f"Starting CTA tracking analysis for {url}")

        # Decide whether to enable proxy rotation from environment
        enable_proxy_rotation_env = (
            os.getenv("ENABLE_PROXY_ROTATION", "false").lower() == "true"
        )

        # Load proxies from environment if enabled
        proxies: List[Dict[str, Any]] = []
        if enable_proxy_rotation_env:
            proxies = load_proxies_from_env()
            if audit_logger:
                audit_logger.info(
                    "Proxy rotation enabled via env; loaded %d proxies", len(proxies)
                )
        else:
            if audit_logger:
                audit_logger.info(
                    "Proxy rotation disabled via env; running CTA analysis without proxies"
                )

        # Ensure URL has protocol
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        
        # Run parallel analysis
        results = await run_parallel_analysis(url, proxies, audit_session_id)
        
        # If no iterations ran, we can't generate per-interaction scenarios.
        if results.total_iterations == 0:
            # Build a more descriptive details message for FAIL status
            details = (
                "Button tracking analysis failed: no button click interactions could be "
                "executed during automated analysis (0 attempts). This usually means no "
                "detectable clickable CTAs or interactions were available, or they were "
                "blocked by overlays or consent banners."
            )

            fail_scenario = [{
                "scenario_id": "button_tracking_summary",
                "scenario_title": "Button Click - Summary",
                "status": "FAIL",
                "category": "Button Click Tracking",
                "details": details,
                "recommendation": "Implement button click tracking properly",
            }]
            if audit_logger:
                audit_logger.info("CTA tracking analysis produced zero iterations; returning FAIL summary")
            return {
                "cta_tracking_results": results,
                "cta_scenarios": fail_scenario,
                "total_interactions": results.total_iterations,
                "successful_interactions": results.successful_interactions,
                "failed_interactions": results.failed_interactions,
                "tracking_calls_with_link_params": results.tracking_calls_with_link_params,
                "navigation_events": results.navigation_events,
                "popup_events": results.popup_events,
                "timeout_events": results.timeout_events
            }

        # Convert to audit engine format.
        #
        # IMPORTANT: "total_iterations" means automated click attempts, not confirmed tracking.
        # We should only emit per-interaction scenarios when there is *any* tracking evidence
        # (i.e., at least one tracking call fired). Otherwise, return a single summary outcome
        # to avoid misleading "0 interactions" style reporting.
        has_tracking_evidence = results.total_tracking_calls > 0

        if (not has_tracking_evidence) and (not emit_interaction_scenarios_on_zero_success):
            details = (
                "Button tracking analysis failed: no tracking calls fired for the attempted "
                f"button/CTA interactions ({results.total_iterations} attempts). "
                "This is not a confirmed '0 interactions' state; it indicates that the automated session "
                "did not capture any Adobe tracking requests after clicks (potentially due to consent banners, "
                "overlays, bot protections, or non-trackable UI elements)."
            )
            fail_scenario = [{
                "scenario_id": "button_tracking_summary",
                "scenario_title": "Button Click - Summary",
                "status": "FAIL",
                "category": "Button Click Tracking",
                "details": details,
                "recommendation": "Implement button click tracking properly",
            }]
            if audit_logger:
                audit_logger.info("CTA tracking analysis captured no tracking calls; returning summary only")
            cta_scenarios = fail_scenario
        else:
            cta_scenarios = _generate_cta_scenarios(results)
        
        if audit_logger:
            audit_logger.info(f"CTA tracking analysis completed: {results.successful_interactions} successful interactions")
        
        return {
            "cta_tracking_results": results,
            "cta_scenarios": cta_scenarios,
            "total_interactions": results.total_iterations,
            "successful_interactions": results.successful_interactions,
            "failed_interactions": results.failed_interactions,
            "tracking_calls_with_link_params": results.tracking_calls_with_link_params,
            "navigation_events": results.navigation_events,
            "popup_events": results.popup_events,
            "timeout_events": results.timeout_events
        }
        
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"CTA tracking analysis failed: {str(e)}")
        logger.error(f"CTA tracking analysis failed: {str(e)}")
        raise



def _has_web_interaction_in_payload(post_data: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """Check AEP XDM for web.webInteraction (button/link). Returns (found, link_name, link_url)."""
    if not post_data:
        return False, None, None
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
        if not isinstance(payload, dict):
            return False, None, None

        def check_xdm(xdm):
            if not isinstance(xdm, dict):
                return None, None, None
            web = xdm.get("web", {})
            wi = web.get("webInteraction") if isinstance(web, dict) else None
            if not isinstance(wi, dict):
                return None, None, None
            name = wi.get("name") or wi.get("linkName")
            url_val = wi.get("URL") or wi.get("linkUrl")
            if name or url_val:
                return str(name) if name else None, str(url_val) if url_val else None
            return None, None, None

        events = payload.get("events", [])
        if isinstance(events, list):
            for ev in events:
                if isinstance(ev, dict):
                    n, u = check_xdm(ev.get("xdm"))
                    if n is not None or u is not None:
                        return True, n, u
        xdm = payload.get("xdm")
        if isinstance(xdm, dict):
            n, u = check_xdm(xdm)
            if n is not None or u is not None:
                return True, n, u
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    return False, None, None


def _extract_event_type_from_payload(post_data: str) -> Optional[str]:
    """Extract eventType from AEP POST payload for duplicate detection."""
    if not post_data:
        return None
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
        if not isinstance(payload, dict):
            return None
        if isinstance(payload.get("events"), list):
            for ev in payload["events"]:
                if isinstance(ev, dict):
                    xdm = ev.get("xdm")
                    if isinstance(xdm, dict) and xdm.get("eventType"):
                        return str(xdm["eventType"])
        if isinstance(payload.get("xdm"), dict) and payload["xdm"].get("eventType"):
            return str(payload["xdm"]["eventType"])
        if payload.get("eventType"):
            return str(payload["eventType"])
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    return None


def _detect_duplicates_within_window(hits: List[Dict], window_secs: float = 1.0) -> Tuple[bool, int]:
    """Same event_type within window_secs = duplicate. Returns (is_duplicate, duplicate_count)."""
    if len(hits) <= 1:
        return False, 0
    by_event_type: Dict[str, List[float]] = {}
    for h in hits:
        et = (h.get("event_type") or "unknown").strip().lower()
        by_event_type.setdefault(et, []).append(h["ts"])
    dup_count = 0
    for et, timestamps in by_event_type.items():
        if len(timestamps) >= 2:
            timestamps.sort()
            if timestamps[-1] - timestamps[0] <= window_secs:
                dup_count += len(timestamps)
    return dup_count > 0, dup_count


async def run_cta_tracking_analysis_with_page(url: str, page, audit_logger=None) -> Dict[str, Any]:
    """AEP Web SDK: use existing page, listen for /interact|/ee, click buttons, check web.webInteraction in XDM."""
    AEP_PATHS = ("/interact", "/ee")
    captured = []
    MAX_BUTTONS = 5
    PAGE_LOAD_WAIT_SECS = 5.0
    BUTTON_CLICK_WINDOW_SECS = 3.0
    DUPLICATE_WINDOW_SECS = 1.0

    def _is_aep_url(u: str) -> bool:
        return any(p in u for p in AEP_PATHS)

    async def on_request(req):
        if req.method != "POST" or not _is_aep_url(req.url):
            return
        post_data = req.post_data
        has_wi, name, link_url = _has_web_interaction_in_payload(post_data)
        event_type = _extract_event_type_from_payload(post_data)
        captured.append({
            "ts": time.time(),
            "url": req.url,
            "has_web_interaction": has_wi,
            "link_name": name,
            "link_url": link_url,
            "event_type": event_type,
        })

    try:
        if audit_logger:
            audit_logger.info(f"Starting AEP CTA tracking for {url}")
        page.on("request", on_request)
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        await handle_cookie_consent(page)
        await asyncio.sleep(PAGE_LOAD_WAIT_SECS)
        if audit_logger:
            audit_logger.info(f"Page load wait: {PAGE_LOAD_WAIT_SECS}s, button window: {BUTTON_CLICK_WINDOW_SECS}s")
        buttons = await page.locator("button, a[href], [role='button'], input[type='button'], input[type='submit']").all()
        buttons = await filter_clickable_elements(buttons)
        buttons = await filter_menu_elements(buttons, page)
        buttons = buttons[:MAX_BUTTONS]
        successful = 0
        with_payload = 0
        scenarios = []
        for i, btn in enumerate(buttons):
            try:
                t0 = time.time()
                captured.clear()
                await btn.scroll_into_view_if_needed()
                await asyncio.sleep(0.3)
                await btn.click(timeout=3000)
                await asyncio.sleep(BUTTON_CLICK_WINDOW_SECS)
                t1 = time.time()
                hits = [c for c in captured if t0 <= c["ts"] <= t1]
                has_call = len(hits) > 0
                has_wi = any(h.get("has_web_interaction") for h in hits)
                is_duplicate, dup_count = _detect_duplicates_within_window(hits, DUPLICATE_WINDOW_SECS)
                if has_call:
                    successful += 1
                if has_wi:
                    with_payload += 1
                btn_info = await get_comprehensive_button_info(btn)
                ev = hits[0] if hits else {}
                evidence = [f"linkName={ev.get('link_name') or 'N/A'}", f"linkUrl={ev.get('link_url') or 'N/A'}"] if ev else []
                if is_duplicate:
                    evidence.append(f"DUPLICATE: {dup_count} calls same event_type within 1 sec")
                    if audit_logger:
                        audit_logger.info(f"AEP CTA button {i+1}: duplicate detected, {dup_count} calls same event_type within 1s")
                if has_wi and not is_duplicate:
                    status = "PASS"
                    details = f"web.webInteraction: {ev.get('link_name') or ev.get('link_url') or 'found'}"
                    recommendation = "Button tracking correct"
                elif has_wi and is_duplicate:
                    status = "WARN"
                    details = f"web.webInteraction present but {dup_count} duplicate call(s) (same event_type within 1 sec)"
                    recommendation = "Review event handlers to avoid multiple sendEvent for single click"
                elif has_call and not is_duplicate:
                    status = "WARN"
                    details = f"web.webInteraction: {ev.get('link_name') or ev.get('link_url') or 'not found'}"
                    recommendation = "Add web.webInteraction with name and URL to sendEvent"
                elif has_call and is_duplicate:
                    status = "WARN"
                    details = f"AEP call(s) captured but duplicate ({dup_count} same event_type within 1 sec), no web.webInteraction"
                    recommendation = "Fix duplicate firing and add web.webInteraction"
                else:
                    status = "FAIL"
                    details = "No /interact or /ee request"
                    recommendation = "Implement button click tracking with AEP sendEvent"
                scenarios.append({
                    "scenario_id": f"aep_cta_{i+1}",
                    "scenario_title": f"AEP Button Click - {_extract_button_name(btn_info)}",
                    "status": status,
                    "evidence": evidence[:3],
                    "details": details,
                    "recommendation": recommendation,
                })
            except Exception as e:
                logger.debug(f"AEP CTA click {i+1} failed: {e}")
                if audit_logger:
                    audit_logger.info(f"AEP CTA click {i+1} error: {e}")
        try:
            page.off("request", on_request)
        except Exception:
            pass
        failed = len(buttons) - successful
        if audit_logger:
            audit_logger.info(f"AEP CTA: {successful} calls, {with_payload} with web.webInteraction, {failed} failed")
        return {
            "cta_scenarios": scenarios,
            "total_interactions": len(buttons),
            "successful_interactions": successful,
            "failed_interactions": failed,
            "tracking_calls_with_link_params": with_payload,
        }
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"AEP CTA tracking failed: {e}")
        logger.error(f"AEP CTA tracking failed: {e}")
        return {
            "cta_scenarios": [{"scenario_id": "aep_cta_error", "scenario_title": "AEP Button Click", "status": "FAIL", "details": str(e), "recommendation": "Check AEP sendEvent for button clicks"}],
            "total_interactions": 0, "successful_interactions": 0, "tracking_calls_with_link_params": 0,
        }


def _extract_button_name(button_info: str) -> str:
    """
    Extract clean button name from button_info string
    Similar to the format used in cta.py reference
    """
    try:
        # Parse the button_info string to extract the main identifier
        # Format is typically: <tag> "text" pos=(x,y) or <tag> [attr="value"] pos=(x,y)
        
        # Look for quoted text first (most common case)
        import re
        quoted_match = re.search(r'"([^"]+)"', button_info)
        if quoted_match:
            return f'<{button_info.split()[0][1:-1]}> "{quoted_match.group(1)}"'
        
        # Look for aria-label
        aria_match = re.search(r'\[aria-label="([^"]+)"\]', button_info)
        if aria_match:
            return f'<{button_info.split()[0][1:-1]}> [aria-label="{aria_match.group(1)}"]'
        
        # Look for title attribute
        title_match = re.search(r'\[title="([^"]+)"\]', button_info)
        if title_match:
            return f'<{button_info.split()[0][1:-1]}> [title="{title_match.group(1)}"]'
        
        # Look for value attribute
        value_match = re.search(r'\[value="([^"]+)"\]', button_info)
        if value_match:
            return f'<{button_info.split()[0][1:-1]}> [value="{value_match.group(1)}"]'
        
        # Look for id attribute
        id_match = re.search(r'\[id="([^"]+)"\]', button_info)
        if id_match:
            return f'<{button_info.split()[0][1:-1]}> [id="{id_match.group(1)}"]'
        
        # Fallback to first part of button_info
        parts = button_info.split()
        if len(parts) >= 2:
            return f'{parts[0]} {parts[1]}'
        
        return button_info
        
    except Exception:
        # If parsing fails, return the original string
        return button_info

def _generate_cta_scenarios(results: AggregatedResults) -> List[Dict[str, Any]]:
    """Generate individual CTA tracking scenarios for audit engine"""
    scenarios = []
    
    # Generate individual button click scenarios based on actual worker results
    for i, worker_result in enumerate(results.worker_results):
        # Skip timeout interactions
        if worker_result.timeout_occurred:
            continue
            
        # Generate individual scenarios for each interaction
        interaction_id = f"cta_interaction_{i+1}"
        
        # Format button info to extract clean button name
        button_name = _extract_button_name(worker_result.button_info)
        
        # Build the details string (like cta.py console output)
        details_parts = [
            f"Target Element: {button_name}",
            ""
        ]
        
        # Determine result and status
        ui_details = ""  # Simple UI-friendly details
        
        if worker_result.success:
            # Tracking call was fired
            if worker_result.tracking_calls == 1:
                result_text = "✓ Single tracking call fired"
                status = "PASS"
                # No ui_details needed for PASS (not shown in UI)
            else:
                result_text = "Duplicate calls detected"
                status = "WARN"
                ui_details = "Button Click - Duplicate calls detected"  # Simple for UI
            details_parts.append(f"Result: {result_text}")
            details_parts.append("")
            
            # Check link tracking
            if worker_result.has_link_tracking:
                details_parts.append(f"  ✓ Link tracking found - {worker_result.link_type or 'Unknown'}")
            else:
                details_parts.append("Link tracking NOT found!")
                details_parts.append("Expected one of: lnk_o, lnk_d, or lnk_e")
                status = "FAIL"  # Override to FAIL if no link tracking
                ui_details = "Button Click - Link tracking missing"  # Simple for UI
            
            recommendation = "Button click tracking is working properly" if status == "PASS" else "Implement button click tracking properly"
            
        else:
            # No tracking call fired
            result_text = "No tracking call fired for button interaction"
            status = "FAIL"
            ui_details = "Button Click - No tracking call fired"  # Simple for UI
            
            details_parts.append(f"Result: {result_text}")
            
            if worker_result.error:
                details_parts.append(f"Error: {worker_result.error}")
            
            recommendation = "Implement button click tracking properly"
        
        # Create single comprehensive scenario per interaction
        scenario_dict = {
            "scenario_id": f"{interaction_id}",
            "scenario_title": f"Button Click - Interaction {i+1}",
            "status": status,
            "category": "Button Click Tracking",
            "evidence": [
                f"Button: {worker_result.button_info}",
                f"Tracking calls: {worker_result.tracking_calls}",
                f"Link tracking: {'Yes - ' + worker_result.link_type if worker_result.has_link_tracking else 'No'}"
            ],
            "details": "\n".join(details_parts),  # Full details for CSV
            "recommendation": recommendation
        }
        
        # Add simplified UI details for FAIL/WARN scenarios only
        if ui_details and status in ["FAIL", "WARN"]:
            scenario_dict["ui_details"] = ui_details
        
        scenarios.append(scenario_dict)
    
    return scenarios

# ============================================================================
# ENTRY POINT (for standalone usage)
# ============================================================================
async def main():
    # Load proxies (prefer env, fall back to file for local CLI usage)
    proxies = load_proxies_from_env()
    if not proxies:
        proxies = load_proxies("proxies.txt")

    # Get URL
    url = input("Enter the webpage URL to check: ").strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    
    if proxies:
        print(f"Loaded {len(proxies)} proxies")
    else:
        print("No proxies found, running without proxy")
    
    # Run parallel analysis
    await run_parallel_analysis(url, proxies)

if __name__ == "__main__":
    asyncio.run(main())