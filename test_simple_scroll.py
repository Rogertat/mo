#!/usr/bin/env python3
"""
Simple test to verify scroll detection logic works
"""

import asyncio
import sys
import os
from playwright.async_api import async_playwright

async def test_simple_scroll_detection():
    print("🔍 Simple Scroll Depth Detection Test")
    print("=" * 50)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            # Navigate to the page
            print(f"DEBUG: Navigating to {url}...")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await page.wait_for_timeout(5000)
            
            # Set up route interception
            captured_requests = []
            
            async def capture_network(route, request):
                url = request.url
                print(f"DEBUG: Route intercepted - {request.method} {url[:100]}...")
                
                # Check if it's a GA4 request
                if 'analytics.google.com' in url and 'g/collect' in url:
                    print(f"DEBUG: GA4 request detected!")
                    # Extract parameters
                    from urllib.parse import parse_qs, urlparse
                    parsed_url = urlparse(url)
                    params = parse_qs(parsed_url.query)
                    # Flatten the params
                    flat_params = {k: v[0] if isinstance(v, list) and len(v) == 1 else v for k, v in params.items()}
                    
                    print(f"DEBUG: Parameters: {flat_params}")
                    
                    # Check for scroll event
                    if flat_params.get('en') == 'scroll':
                        print(f"DEBUG: *** SCROLL EVENT DETECTED ***")
                        print(f"DEBUG: Scroll percent: {flat_params.get('epn.percent_scrolled', 'N/A')}")
                        captured_requests.append({
                            'url': url,
                            'params': flat_params,
                            'scroll_percent': flat_params.get('epn.percent_scrolled')
                        })
                
                await route.continue_()
            
            # Set up route interception
            await page.route('**/*', capture_network)
            print(f"DEBUG: Route interception set up")
            
            # Simulate scrolling
            print(f"DEBUG: Starting scroll simulation...")
            
            # Scroll to 90%
            await page.evaluate("window.scrollTo(0, Math.floor(document.body.scrollHeight * 90/100))")
            print(f"DEBUG: Scrolled to 90%")
            
            # Wait for analytics
            await page.wait_for_timeout(5000)
            
            # Check results
            print(f"\n📊 RESULTS:")
            print(f"Captured requests: {len(captured_requests)}")
            
            if captured_requests:
                print(f"✅ SUCCESS: Scroll events detected!")
                for req in captured_requests:
                    print(f"  - Scroll percent: {req['scroll_percent']}")
            else:
                print(f"❌ FAILED: No scroll events detected")
            
            await browser.close()
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_simple_scroll_detection())
