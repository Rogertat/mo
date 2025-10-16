#!/usr/bin/env python3
"""
Test scroll depth detection on different websites to verify functionality
"""

import asyncio
import sys
import os
from playwright.async_api import async_playwright

# Add the backend directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine

async def test_different_websites():
    print("🔍 DEBUG: Testing Scroll Depth Detection on Different Websites")
    print("=" * 70)
    
    # Test URLs - using websites that are likely to have scroll tracking
    test_urls = [
        "https://www.google.com",
        "https://www.github.com", 
        "https://www.stackoverflow.com",
        "https://www.reddit.com"
    ]
    
    try:
        # Initialize the audit engine with a mock database
        engine = AdvancedAnalyticsAuditEngine(db=None)
        
        for i, url in enumerate(test_urls, 1):
            print(f"\n{'='*20} TEST {i}: {url} {'='*20}")
            
            try:
                # Use Playwright directly to test scroll depth detection
                async with async_playwright() as p:
                    browser = await p.chromium.launch(headless=False)
                    context = await browser.new_context()
                    page = await context.new_page()
                    
                    # Navigate to the page
                    print(f"DEBUG: Navigating to {url}...")
                    await page.goto(url, wait_until='domcontentloaded', timeout=30000)
                    await page.wait_for_timeout(3000)
                    
                    # Check if the page has analytics
                    analytics_present = await page.evaluate("""
                        (() => {
                            const hasGA = !!window.gtag || !!window.ga || !!window.google_tag_manager;
                            const hasGTM = !!window.google_tag_manager;
                            const hasGA4 = !!window.gtag;
                            return { hasGA, hasGTM, hasGA4 };
                        })()
                    """)
                    print(f"DEBUG: Analytics present: {analytics_present}")
                    
                    if analytics_present['hasGA']:
                        # Run the scroll depth detection method directly
                        scroll_result = await engine._check_scroll_depth_tracking(page, [])
                        
                        print(f"\n📊 SCROLL DEPTH RESULTS for {url}:")
                        print(f"Status: {scroll_result.get('status', 'UNKNOWN')}")
                        print(f"Details: {scroll_result.get('details', 'No details')}")
                        print(f"Evidence Count: {len(scroll_result.get('evidence', []))}")
                        
                        if scroll_result.get('gtm_scroll_events'):
                            print(f"GTM/GA4 Scroll Events: {len(scroll_result['gtm_scroll_events'])}")
                            for event in scroll_result['gtm_scroll_events']:
                                print(f"  - {event}")
                        
                        if scroll_result.get('scroll_detection_methods'):
                            print(f"Detection Methods: {scroll_result['scroll_detection_methods']}")
                        
                        # Check if the fix worked
                        if scroll_result.get('status') == 'PASS':
                            print(f"✅ SUCCESS: Scroll depth tracking detected!")
                        elif scroll_result.get('status') == 'FAIL':
                            print(f"❌ FAILED: No scroll depth tracking detected")
                        else:
                            print(f"⚠️  UNKNOWN: Unexpected status")
                    else:
                        print(f"⚠️  SKIPPED: No analytics detected on this page")
                    
                    await browser.close()
                    
            except Exception as e:
                print(f"❌ ERROR testing {url}: {e}")
                continue
            
            print(f"\n{'='*70}")
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_different_websites())
