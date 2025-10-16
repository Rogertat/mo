#!/usr/bin/env python3
"""
Test fixed audit engine on HLB website
"""

import asyncio
import sys
import os
from playwright.async_api import async_playwright

# Add the backend directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine

async def test_fixed_audit_engine():
    print("🔍 DEBUG: Testing Fixed Audit Engine on HLB Website")
    print("=" * 70)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    print("Using FIXED audit engine with route interception")
    
    try:
        # Initialize the audit engine with a mock database
        engine = AdvancedAnalyticsAuditEngine(db=None)
        
        # Use Playwright directly to test scroll depth detection
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            # Navigate to the page
            print(f"DEBUG: Navigating to {url}...")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await page.wait_for_timeout(5000)
            
            # Check if the page has analytics
            analytics_present = await page.evaluate("""
                (() => {
                    const hasGA = !!window.gtag || !!window.ga || !!window.google_tag_manager;
                    const hasGTM = !!window.google_tag_manager;
                    const hasGA4 = !!window.gtag;
                    const hasAdobe = !!window.s || !!window.s_gi || document.querySelector('script[src*="AppMeasurement"]');
                    return { hasGA, hasGTM, hasGA4, hasAdobe };
                })()
            """)
            print(f"DEBUG: Analytics present: {analytics_present}")
            
            if analytics_present['hasGA'] or analytics_present['hasAdobe']:
                # Run the scroll depth detection method directly
                scroll_result = await engine._check_scroll_depth_tracking(page, [])
                
                print(f"\n📊 FIXED AUDIT ENGINE RESULTS for {url}:")
                print(f"Status: {scroll_result.get('status', 'UNKNOWN')}")
                print(f"Details: {scroll_result.get('details', 'No details')}")
                print(f"Evidence Count: {len(scroll_result.get('evidence', []))}")
                
                if scroll_result.get('evidence'):
                    print(f"\nEvidence:")
                    for i, evidence in enumerate(scroll_result.get('evidence', []), 1):
                        print(f"  {i}. {evidence}")
                
                if scroll_result.get('adobe_scroll_events'):
                    print(f"\nAdobe Scroll Events: {len(scroll_result['adobe_scroll_events'])}")
                    for event in scroll_result['adobe_scroll_events']:
                        print(f"  - {event}")
                
                if scroll_result.get('gtm_scroll_events'):
                    print(f"\nGTM/GA4 Scroll Events: {len(scroll_result['gtm_scroll_events'])}")
                    for event in scroll_result['gtm_scroll_events']:
                        print(f"  - {event}")
                
                if scroll_result.get('websdk_scroll_events'):
                    print(f"\nWebSDK Scroll Events: {len(scroll_result['websdk_scroll_events'])}")
                    for event in scroll_result['websdk_scroll_events']:
                        print(f"  - {event}")
                
                if scroll_result.get('scroll_detection_methods'):
                    print(f"\nDetection Methods: {scroll_result['scroll_detection_methods']}")
                
                # Check if the fix worked
                if scroll_result.get('status') == 'PASS':
                    print(f"\n✅ SUCCESS: Scroll depth tracking detected!")
                elif scroll_result.get('status') == 'WARN':
                    print(f"\n⚠️  PARTIAL: Some scroll depth tracking detected")
                elif scroll_result.get('status') == 'FAIL':
                    print(f"\n❌ FAILED: No scroll depth tracking detected")
                else:
                    print(f"\n⚠️  UNKNOWN: Unexpected status")
            else:
                print(f"⚠️  SKIPPED: No analytics detected on this page")
            
            await browser.close()
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_fixed_audit_engine())
