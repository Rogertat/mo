#!/usr/bin/env python3
"""
CTA Tracking Engine - Comprehensive Button Click Detection
Adapted from cta.py for integration with the audit system
"""

import asyncio
import re
import random
from urllib.parse import urlparse, parse_qs, unquote
from typing import Dict, List, Any, Optional
from playwright.async_api import Page

def check_link_tracking_in_payload(url):
    """
    Check if the URL contains link tracking parameters (lnk_o, lnk_d, or lnk_e)
    
    Args:
        url: The beacon URL to check
        
    Returns:
        tuple: (has_link_tracking, link_type)
    """
    if 'lnk_o=' in url or 'pe=lnk_o' in url:
        return True, 'lnk_o (Custom Link)'
    elif 'lnk_d=' in url or 'pe=lnk_d' in url:
        return True, 'lnk_d (Download Link)'
    elif 'lnk_e=' in url or 'pe=lnk_e' in url:
        return True, 'lnk_e (Exit Link)'
    return False, None


async def handle_cookie_consent(page: Page) -> bool:
    """
    Handle cookie consent popups - reusable function
    
    Args:
        page: The page object
        
    Returns:
        bool: True if cookie handled, False if not found
    """
    try:
        cookie_selectors = [
            'button:has-text("Accept")',
            'button:has-text("accept")',
            'button:has-text("Agree")',
            'button:has-text("I agree")',
            'button:has-text("Allow")',
            '[id*="accept"]',
            '[class*="accept"]',
            '.cookie-accept',
            '#cookie-accept'
        ]
        
        for selector in cookie_selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=1000):
                    await button.click()
                    await asyncio.sleep(3)
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False

async def filter_clickable_elements(buttons: List, page: Page) -> List:
    """
    Filter out non-clickable or truly empty decorative elements
    Keep: buttons/links with text, aria-label, or title (including icon buttons)
    Remove: decorative spans/divs with no text/labels, hidden elements
    
    Args:
        buttons: List of element handles
        page: The page object
        
    Returns:
        list: Filtered list of clickable elements
    """
    filtered = []
    filtered_count = 0
    
    for button in buttons:
        try:
            # Check visibility and enabled state
            is_visible = await button.is_visible()
            is_enabled = await button.is_enabled()
            
            if not is_visible or not is_enabled:
                filtered_count += 1
                continue
            
            # Get element info
            tag_name = await button.evaluate('el => el.tagName.toLowerCase()')
            inner_text = await button.inner_text()
            aria_label = await button.get_attribute('aria-label')
            title = await button.get_attribute('title')
            
            # Check if element has any meaningful content
            has_text = inner_text and inner_text.strip()
            has_aria = aria_label and aria_label.strip()
            has_title = title and title.strip()
            
            # If it's a decorative element (span/div) with no content, skip it
            if tag_name in ['span', 'div']:
                if not (has_text or has_aria or has_title):
                    filtered_count += 1
                    continue
            
            # Keep all buttons and links (even without text - they might be icon buttons)
            filtered.append(button)
            
        except Exception:
            # If we can't check, keep it to be safe
            filtered.append(button)
    
    return filtered

async def check_popup_exists(page: Page) -> bool:
    """
    Check if a popup/modal is currently visible
    
    Args:
        page: The page object
        
    Returns:
        bool: True if popup exists
    """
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
    except Exception:
        return False

async def try_close_button(page: Page) -> bool:
    """Try clicking X/Close button"""
    close_selectors = [
        'button[aria-label*="close" i]',
        'button[aria-label*="Close" i]',
        'button[title*="close" i]',
        'button[title*="Close" i]',
        'button.close',
        '.modal-close',
        '.popup-close',
        '[class*="close-button"]',
        '[id*="close-button"]',
        'button:has-text("×")',
        'button:has-text("✕")'
    ]
    
    for selector in close_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=500):
                await button.click(timeout=1000)
                return True
        except Exception:
            continue
    return False

async def try_escape_key(page: Page) -> bool:
    """Try pressing ESC key"""
    try:
        await page.keyboard.press('Escape')
        return True
    except Exception:
        return False

async def try_backdrop_click(page: Page) -> bool:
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
    except Exception:
        return False

async def try_cancel_button(page: Page) -> bool:
    """Try clicking cancel/no thanks buttons"""
    cancel_selectors = [
        'button:has-text("Cancel")',
        'button:has-text("cancel")',
        'button:has-text("No thanks")',
        'button:has-text("no thanks")',
        'button:has-text("Maybe later")',
        'button:has-text("Skip")',
        'button:has-text("skip")',
        'button:has-text("Close")',
        'button:has-text("close")'
    ]
    
    for selector in cancel_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=500):
                await button.click(timeout=1000)
                return True
        except Exception:
            continue
    return False

async def try_js_removal(page: Page) -> bool:
    """Last resort: remove popup via JavaScript"""
    try:
        await page.evaluate("""
            () => {
                const modals = document.querySelectorAll(
                    '[role="dialog"], .modal, .popup, [class*="dialog"], [class*="modal"]'
                );
                modals.forEach(modal => modal.remove());
                
                // Remove backdrops
                const backdrops = document.querySelectorAll(
                    '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                );
                backdrops.forEach(backdrop => backdrop.remove());
                
                // Re-enable body scroll
                document.body.style.overflow = '';
                document.documentElement.style.overflow = '';
            }
        """)
        return True
    except Exception:
        return False

async def escape_popup(page: Page) -> tuple[bool, Optional[str]]:
    """
    Try non-destructive methods to close popup
    Priority: X button → ESC key → backdrop click → cancel buttons → JS removal
    
    Args:
        page: The page object
        
    Returns:
        tuple: (success, method_used)
    """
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
                await asyncio.sleep(1)
                # Verify popup is gone
                popup_gone = not await check_popup_exists(page)
                if popup_gone:
                    return True, method_name
        except Exception:
            continue
    
    return False, None

async def handle_navigation_and_new_tabs(page: Page, context, original_url: str) -> bool:
    """
    Handle new tabs and navigation
    Close new tabs, return to original page if navigated
    
    Args:
        page: The main page object
        context: Browser context
        original_url: Original page URL before interaction
        
    Returns:
        bool: True if navigation occurred
    """
    navigation_occurred = False
    
    try:
        # Get all pages in context
        all_pages = context.pages
        
        # Close any new tabs (pages other than the main one)
        if len(all_pages) > 1:
            for p in all_pages:
                if p != page:
                    await p.close()
            navigation_occurred = True
        
        # Check if main page navigated away
        if page.url != original_url:
            await page.go_back(timeout=10000)
            await asyncio.sleep(3)
            navigation_occurred = True
            
    except Exception as e:
        pass
    
    return navigation_occurred

async def refresh_and_recover(page: Page, url: str) -> bool:
    """
    Refresh page and re-initialize
    Used when popup escape fails
    
    Args:
        page: The page object
        url: URL to reload
        
    Returns:
        bool: Success status
    """
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=120000)
        try:
            await page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        await asyncio.sleep(2)
        
        # Re-handle cookie consent
        cookie_handled = await handle_cookie_consent(page)
        if cookie_handled:
            print("✓ Cookie consent re-accepted after refresh")
        await asyncio.sleep(2)
        
        return True
    except Exception:
        return False

async def detect_comprehensive_tracking(page: Page, analytics_events: List[Dict], url: str) -> Dict[str, Any]:
    """
    Comprehensive button click detection and tracking validation
    Adapted from cta.py for integration with audit system
    
    Args:
        page: The page object
        analytics_events: List of analytics events captured
        url: The webpage URL being tested
        
    Returns:
        dict: Comprehensive tracking results
    """
    
    # Initialize results structure
    results = {
        'buttons_detected': [],
        'button_click_events_detected': False,
        'click_events_count': 0,
        'link_tracking_params_detected': False,
        'link_tracking_types': [],
        'duplicate_call_events': 0,
        'interaction_results': [],
        'total_interactions_tested': 0,
        'successful_tracking_count': 0,
        'failed_tracking_count': 0,
        'evidence': [],
        'status': 'UNKNOWN',
        'details': '',
        'recommendation': ''
    }
    
    try:
        print(f"\n{'='*80}")
        print(f"Testing URL: {url}")
        print(f"{'='*80}\n")
        
        # Step 1: Check if analytics is implemented
        initial_ss_calls = [event for event in analytics_events if '/b/ss/' in event.get('url', '')]
        
        if len(initial_ss_calls) == 0:
            print("\n❌ Adobe Analytics NOT implemented - No /b/ss/ calls detected")
            results['status'] = 'FAIL'
            results['details'] = 'Adobe Analytics not implemented'
            results['recommendation'] = 'Implement Adobe Analytics tracking'
            return results
        
        print(f"\n✓ Adobe Analytics detected - {len(initial_ss_calls)} initial /b/ss/ call(s) found")
        print(f"{'='*80}\n")
        
        # Step 2: Find all clickable buttons
        print("Finding clickable buttons on the page...")
        
        # Scroll through the page to load lazy elements
        print("Scrolling page to load all elements...")
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 4)")
        await asyncio.sleep(1)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
        await asyncio.sleep(1)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 3 / 4)")
        await asyncio.sleep(1)
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(1)
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(1)
        
        buttons = await page.locator('button, a, [role="button"], input[type="button"], input[type="submit"]').all()
        
        # Filter out non-clickable elements
        buttons = await filter_clickable_elements(buttons, page)
        
        if len(buttons) == 0:
            print("⚠️  No clickable elements found on the page")
            results['status'] = 'INFO'
            results['details'] = 'No clickable elements found on page'
            results['recommendation'] = 'N/A - No clickable elements present'
            return results
        
        print(f"Found {len(buttons)} clickable elements\n")
        results['buttons_detected'] = [{'count': len(buttons)}]
        results['evidence'].append(f'Detected {len(buttons)} clickable elements on page')
        
        # Step 3: Handle cookie consent
        print("Handling cookie consent...")
        cookie_handled = await handle_cookie_consent(page)
        if cookie_handled:
            print("✓ Cookie consent accepted")
            results['evidence'].append('Cookie consent handled')
        
        # Additional wait after cookie consent
        await asyncio.sleep(5)
        
        # Step 4: Perform interactions on random buttons (5 base iterations + popup compensation)
        # Start with 5 interactions; add extra interactions only when popups are encountered
        max_iterations = min(5, len(buttons))
        popup_compensation_count = 0
        max_popup_compensations = 3  # Maximum extra interactions for popups
        
        print(f"\n🎯 INTERACTION TESTING")
        print(f"Found {len(buttons)} interactive elements")
        print(f"Base interactions: {max_iterations}")
        tested_buttons = []
        interaction_calls = []
        
        # Track all /b/ss/ calls during interactions (matching cta.py approach)
        all_ss_calls = []
        initial_call_count = 0
        
        # Context-level network tracking (catches all requests including new tabs)
        async def handle_context_request(request):
            url_str = request.url
            if '/b/ss/' in url_str:
                all_ss_calls.append(url_str)
                interaction_calls.append(url_str)
        
        # Set up context-level request tracking
        page.context.on("request", handle_context_request)
        
        # Get initial calls count
        initial_call_count = len(all_ss_calls)
        
        # Calculate total iterations including popup compensation
        total_iterations = max_iterations + popup_compensation_count
        
        for iteration in range(total_iterations):
            is_popup_compensation = iteration >= max_iterations
            iteration_type = "popup compensation" if is_popup_compensation else "regular"
            
            print(f"\n{'─'*80}")
            print(f"ITERATION {iteration + 1} of {total_iterations} ({iteration_type})")
            print(f"{'─'*80}")
            
            # Select a random button that hasn't been tested
            available_buttons = [b for b in buttons if b not in tested_buttons]
            if not available_buttons:
                print("No more untested buttons available")
                break
            
            button = random.choice(available_buttons)
            tested_buttons.append(button)
            
            # Get button info
            try:
                button_text = await button.inner_text()
                button_text = button_text.strip()[:50] if button_text else "No text"
            except Exception:
                button_text = "Unable to get text"
            
            try:
                tag_name = await button.evaluate('el => el.tagName.toLowerCase()')
            except Exception:
                tag_name = "unknown"
            
            print(f"\nTarget Element: <{tag_name}> \"{button_text}\"")
            
            # Store original state
            original_url = page.url
            calls_before_click = len(all_ss_calls)
            
            # Clear interaction calls tracker (matching cta.py)
            interaction_calls.clear()
            
            # Perform the click
            try:
                # Scroll button into view
                await button.scroll_into_view_if_needed()
                await asyncio.sleep(0.5)
                
                print("Clicking element...")
                await button.click(timeout=5000)
                
                # Wait for interaction to complete
                await asyncio.sleep(5)
                
                # Handle navigation and new tabs
                nav_occurred = await handle_navigation_and_new_tabs(page, page.context, original_url)
                if nav_occurred:
                    print("✓ Navigation detected, returned to original page")
                
                # Check for popup
                popup_exists = await check_popup_exists(page)
                
                if popup_exists:
                    print("✓ Popup detected")
                    
                    # Add popup compensation if this is a regular iteration and we haven't exceeded max
                    if not is_popup_compensation and popup_compensation_count < max_popup_compensations:
                        popup_compensation_count += 1
                        total_iterations = max_iterations + popup_compensation_count
                        print(f"📝 Added popup compensation interaction (total: {popup_compensation_count})")
                    
                    # Try clicking Continue/Proceed buttons
                    popup_selectors = [
                        'button:has-text("Continue")',
                        'button:has-text("continue")',
                        'button:has-text("Proceed")',
                        'button:has-text("proceed")',
                        'button:has-text("Yes")',
                        'button:has-text("yes")',
                        'button:has-text("OK")',
                        'button:has-text("Ok")',
                        'button:has-text("Confirm")',
                        'button:has-text("confirm")',
                        'a:has-text("Continue")',
                        'a:has-text("continue")'
                    ]
                    
                    popup_button_clicked = False
                    for selector in popup_selectors:
                        try:
                            popup_button = page.locator(selector).first
                            if await popup_button.is_visible(timeout=1000):
                                await popup_button.click()
                                await asyncio.sleep(2)
                                popup_button_clicked = True
                                break
                        except Exception:
                            continue
                    
                    # Check if API calls were triggered (matching cta.py)
                    new_calls = len(interaction_calls)
                    
                    if new_calls == 0:
                        print("⚠️  Popup interaction - No tracking call fired")
                        
                        # Attempt to escape popup
                        escape_success, escape_method = await escape_popup(page)
                        
                        if escape_success:
                            print(f"✓ Popup closed using: {escape_method}")
                            
                            # Wait for delayed tracking
                            await asyncio.sleep(5)
                            
                            # Check again for delayed calls
                            delayed_calls = len(interaction_calls)
                            if delayed_calls > 0:
                                print(f"✓ Delayed tracking call captured after popup")
                                new_calls = delayed_calls
                            else:
                                print("⚠️  No tracking call fired for this interaction")
                        else:
                            print("⚠️  All escape methods failed")
                else:
                    # No popup detected
                    try:
                        await page.wait_for_load_state("networkidle", timeout=10000)
                    except Exception:
                        pass
                    await asyncio.sleep(2)
                
                # Final check and validation (matching cta.py)
                new_calls = len(interaction_calls)
                
                # Record interaction result
                interaction_result = {
                    'iteration': iteration + 1,
                    'element': f'<{tag_name}> "{button_text}"',
                    'calls_fired': new_calls,
                    'status': 'SUCCESS' if new_calls > 0 else 'FAILED',
                    'interaction_type': iteration_type,
                    'popup_detected': popup_exists,
                    'popup_handled': popup_exists and (popup_button_clicked or escape_success if 'escape_success' in locals() else False)
                }
                
                # Categorize interaction result
                if new_calls == 0:
                    print("Result: ❌ FAIL - No tracking call fired for this interaction")
                    results['failed_tracking_count'] += 1
                    interaction_result['status'] = 'FAIL'
                    interaction_result['result_category'] = 'FAIL'
                    interaction_result['failure_reason'] = 'No analytics tracking call detected'
                elif new_calls == 1:
                    print(f"Result: ✅ PASS - Single tracking call fired")
                    results['successful_tracking_count'] += 1
                    results['button_click_events_detected'] = True
                    results['click_events_count'] += 1
                    interaction_result['status'] = 'SUCCESS'
                    interaction_result['result_category'] = 'PASS'
                else:
                    print(f"Result: ⚠️  WARN - DUPLICATE CALLS FOUND - {new_calls} tracking calls fired!")
                    print("         Expected: 1 call per interaction")
                    results['duplicate_call_events'] += 1
                    results['successful_tracking_count'] += 1
                    results['button_click_events_detected'] = True
                    results['click_events_count'] += new_calls
                    interaction_result['status'] = 'SUCCESS'
                    interaction_result['result_category'] = 'WARN'
                    interaction_result['warning_reason'] = f'Duplicate calls detected ({new_calls} calls instead of 1)'
                
                # Check payloads for link tracking parameters (matching cta.py)
                if new_calls > 0:
                    print("\nChecking tracking call payload(s)...")
                    
                    for idx, call_url in enumerate(interaction_calls, 1):
                        has_link_tracking, link_type = check_link_tracking_in_payload(call_url)
                        
                        if has_link_tracking:
                            print(f"  Call {idx}: ✓ Link tracking found - {link_type}")
                            results['link_tracking_params_detected'] = True
                            if link_type not in results['link_tracking_types']:
                                results['link_tracking_types'].append(link_type)
                            results['evidence'].append(f"Link tracking found ({link_type})")
                        else:
                            print(f"  Call {idx}: ❌ ERROR - Link tracking NOT found!")
                            print(f"           Expected one of: lnk_o, lnk_d, or lnk_e")
                            results['evidence'].append(f"Missing link tracking parameters in call {idx}")
                
                results['interaction_results'].append(interaction_result)
                print(f"\nInteraction {iteration + 1} complete. Moving to next iteration...")
                await asyncio.sleep(1)
                
            except Exception as e:
                print(f"⚠️  Failed to complete interaction: {str(e)}")
                results['interaction_results'].append({
                    'iteration': iteration + 1,
                    'element': f'<{tag_name}> "{button_text}"',
                    'calls_fired': 0,
                    'status': 'ERROR',
                    'error': str(e)
                })
                results['failed_tracking_count'] += 1
                continue
        
        # Final results
        results['total_interactions_tested'] = len(results['interaction_results'])
        
        # Log testing results
        print(f"\n🎯 TESTING COMPLETE")
        print(f"Total interactions attempted (including popup compensations): {results['total_interactions_tested']}")
        
        # Categorize results for frontend display
        fail_cases = [r for r in results['interaction_results'] if r.get('result_category') == 'FAIL']
        warn_cases = [r for r in results['interaction_results'] if r.get('result_category') == 'WARN']
        pass_cases = [r for r in results['interaction_results'] if r.get('result_category') == 'PASS']
        
        # Add categorized results to main results for frontend
        results['categorized_results'] = {
            'pass_cases': pass_cases,
            'warn_cases': warn_cases,
            'fail_cases': fail_cases,
            'summary': {
                'total_interactions': results['total_interactions_tested'],
                'pass_count': len(pass_cases),
                'warn_count': len(warn_cases),
                'fail_count': len(fail_cases),
                'total_calls_captured': len(all_ss_calls),
                'initial_calls': initial_call_count,
                'interaction_calls': len(all_ss_calls) - initial_call_count
            }
        }
        
        # Add detailed failure and warning information for frontend
        results['detailed_issues'] = []
        
        # Add FAIL cases to detailed issues
        for i, case in enumerate(fail_cases, 1):
            issue = {
                'type': 'FAIL',
                'case_number': i,
                'element': case['element'],
                'calls_fired': case['calls_fired'],
                'reason': case.get('failure_reason', 'No tracking call detected'),
                'interaction_type': case.get('interaction_type', 'regular'),
                'popup_detected': case.get('popup_detected', False),
                'popup_handled': case.get('popup_handled', False),
                'iteration': case.get('iteration', i)
            }
            results['detailed_issues'].append(issue)
        
        # Add WARN cases to detailed issues
        for i, case in enumerate(warn_cases, 1):
            issue = {
                'type': 'WARN',
                'case_number': i,
                'element': case['element'],
                'calls_fired': case['calls_fired'],
                'reason': case.get('warning_reason', 'Duplicate calls detected'),
                'interaction_type': case.get('interaction_type', 'regular'),
                'popup_detected': case.get('popup_detected', False),
                'popup_handled': case.get('popup_handled', False),
                'iteration': case.get('iteration', i)
            }
            results['detailed_issues'].append(issue)
        
        # Add PASS cases summary
        results['pass_summary'] = []
        for i, case in enumerate(pass_cases, 1):
            pass_item = {
                'case_number': i,
                'element': case['element'],
                'calls_fired': case['calls_fired'],
                'iteration': case.get('iteration', i)
            }
            results['pass_summary'].append(pass_item)
        
        # Set final status and recommendations
        if results['button_click_events_detected']:
            results['status'] = 'PASS'
            details_parts = [f"Button/link tracking detected ({results['click_events_count']} events)"]
            if results['link_tracking_params_detected']:
                details_parts.append(f"link types: {', '.join(results['link_tracking_types'])}")
            if results['duplicate_call_events']:
                details_parts.append(f"duplicates: {results['duplicate_call_events']}")
            results['details'] = '; '.join(details_parts)
            results['recommendation'] = 'Continue monitoring; ensure one call per interaction and use lnk_o/d/e appropriately'
        else:
            results['status'] = 'WARN'
            results['details'] = 'No button click tracking detected'
            results['recommendation'] = 'Implement click tracking using s.tl() with pe=lnk_o/d/e and meaningful labels'
        
        # Add individual scenarios for each interaction (excluding timeouts)
        results['individual_scenarios'] = []
        results['ui_scenarios'] = []  # Only WARN and FAIL for UI
        results['downloadable_scenarios'] = []  # All scenarios for download
        
        for i, interaction in enumerate(results['interaction_results']):
            # Skip timeout scenarios
            if interaction.get('status') == 'TIMEOUT' or interaction.get('result_category') == 'TIMEOUT':
                continue
                
            # Map result category to standard audit statuses
            category_mapping = {
                'PASS': 'PASS',
                'WARN': 'WARN',
                'FAIL': 'FAIL',
                'ERROR': 'FAIL'
            }
            mapped_status = category_mapping.get(interaction.get('result_category', 'FAIL'), 'UNKNOWN')
            
            # Build clean evidence (no PASS/FAIL/WARN text)
            evidence_parts = [f"Interaction {i+1}: {interaction['element']} - {interaction['calls_fired']} tracking calls fired"]
            if interaction.get('popup_detected'):
                evidence_parts.append(f"Popup detected and {'handled' if interaction.get('popup_handled') else 'not handled'}")
            if interaction.get('interaction_type') == 'popup compensation':
                evidence_parts.append("Popup compensation interaction")
            
            # Build clean details (no PASS/FAIL/WARN text)
            details_parts = [f"Tested {interaction['element']} - {interaction['calls_fired']} analytics calls detected"]
            if interaction.get('failure_reason'):
                details_parts.append(interaction['failure_reason'])
            elif interaction.get('warning_reason'):
                details_parts.append(interaction['warning_reason'])
            else:
                details_parts.append("Tracking call detected successfully")
            
            # Build recommendation based on result
            if interaction.get('result_category') == 'FAIL':
                recommendation = 'Implement click tracking for this element using s.tl() with proper link tracking parameters'
            elif interaction.get('result_category') == 'WARN':
                recommendation = 'Fix duplicate tracking calls - ensure only one call per interaction'
            else:
                recommendation = 'Ensure proper link tracking parameters (lnk_o/d/e) are used'
            
            # Create base scenario
            scenario = {
                'scenario_id': f'cta_interaction_{i+1}',
                'scenario_title': f'Button Click Test {i+1}: {interaction["element"]}',
                'status': mapped_status,
                'evidence': evidence_parts,
                'details': '; '.join(details_parts),
                'recommendation': recommendation,
                'category': 'Button Click Tracking',
                'interaction_type': interaction.get('interaction_type', 'regular'),
                'popup_detected': interaction.get('popup_detected', False),
                'popup_handled': interaction.get('popup_handled', False),
                'result_category': interaction.get('result_category', 'FAIL'),
                'failure_reason': interaction.get('failure_reason'),
                'warning_reason': interaction.get('warning_reason'),
                'calls_fired': interaction.get('calls_fired', 0)
            }
            
            # Add to all scenarios for download
            results['individual_scenarios'].append(scenario)
            results['downloadable_scenarios'].append(scenario)
            
            # Only add WARN and FAIL to UI scenarios
            if mapped_status in ['WARN', 'FAIL']:
                results['ui_scenarios'].append(scenario)
        
        return results
        
    except Exception as e:
        print(f"\n❌ Error during testing: {str(e)}")
        results['status'] = 'UNKNOWN'
        results['details'] = f'Error during analysis: {str(e)}'
        results['recommendation'] = 'Manual review required'
        return results
 