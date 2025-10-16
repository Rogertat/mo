#!/usr/bin/env python3
"""
Debug network capture on HLB website to understand why scroll events aren't being captured
"""

import asyncio
import sys
import os
from playwright.async_api import async_playwright

async def debug_network_capture():
    print("🔍 DEBUG: Network Capture Debug on HLB Website")
    print("=" * 70)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            # Capture ALL network requests
            all_requests = []
            
            async def capture_all_requests(route, request):
                url = request.url
                method = request.method
                
                # Log ALL requests to see what's happening
                print(f"DEBUG: Request captured - {method} {url[:100]}...")
                
                # Check if it's analytics-related
                is_analytics = any(pattern in url for pattern in [
                    '/b/ss/', 'omtrdc.net', '2o7.net', 'smetrics.', 'metrics.', 
                    'google-analytics.com', 'googletagmanager.com', 'adobedtm.com', 
                    'adobe.com', 'edge.adobedc.net'
                ])
                
                if is_analytics:
                    print(f"DEBUG: *** ANALYTICS REQUEST *** {method} {url}")
                    
                    # Try to get payload
                    payload = {}
                    if method.upper() == 'POST':
                        try:
                            post_data = await request.post_data()
                            if post_data:
                                print(f"DEBUG: POST data: {post_data[:200]}...")
                        except Exception as e:
                            print(f"DEBUG: Error getting POST data: {e}")
                    else:
                        print(f"DEBUG: GET request - checking URL params")
                    
                    all_requests.append({
                        'url': url,
                        'method': method,
                        'is_analytics': True,
                        'timestamp': asyncio.get_event_loop().time()
                    })
                else:
                    all_requests.append({
                        'url': url,
                        'method': method,
                        'is_analytics': False,
                        'timestamp': asyncio.get_event_loop().time()
                    })
                
                await route.continue_()
            
            # Set up route interception
            await page.route('**/*', capture_all_requests)
            
            # Navigate to the page
            print(f"DEBUG: Navigating to {url}...")
            await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            await page.wait_for_timeout(5000)
            
            print(f"\nDEBUG: Initial page load complete. Total requests: {len(all_requests)}")
            analytics_requests = [r for r in all_requests if r['is_analytics']]
            print(f"DEBUG: Analytics requests during page load: {len(analytics_requests)}")
            
            # Now test scroll simulation
            print(f"\nDEBUG: Starting scroll simulation...")
            
            # Get page height
            page_height = await page.evaluate('document.body.scrollHeight')
            print(f"DEBUG: Page height: {page_height}px")
            
            # Scroll to 90% (where the standalone engine detected scroll events)
            print(f"DEBUG: Scrolling to 90%...")
            await page.evaluate(f'window.scrollTo(0, {page_height * 0.90})')
            await asyncio.sleep(3)  # Wait like standalone engine
            
            # Check for new requests
            new_requests = len(all_requests)
            print(f"DEBUG: Total requests after scroll: {new_requests}")
            
            # Scroll to 100%
            print(f"DEBUG: Scrolling to 100%...")
            await page.evaluate(f'window.scrollTo(0, {page_height})')
            await asyncio.sleep(3)
            
            final_requests = len(all_requests)
            print(f"DEBUG: Total requests after final scroll: {final_requests}")
            
            # Analyze all analytics requests
            analytics_requests = [r for r in all_requests if r['is_analytics']]
            print(f"\nDEBUG: Total analytics requests captured: {len(analytics_requests)}")
            
            for i, req in enumerate(analytics_requests, 1):
                print(f"  {i}. {req['method']} {req['url'][:100]}...")
                
                # Check for scroll-related parameters
                url_lower = req['url'].lower()
                if 'scroll' in url_lower or 'percent' in url_lower or 'en=scroll' in url_lower:
                    print(f"     *** POTENTIAL SCROLL EVENT ***")
                if 'epn.percent_scrolled' in url_lower:
                    print(f"     *** GA4 SCROLL PERCENT DETECTED ***")
                if 't=scroll' in url_lower:
                    print(f"     *** GA4 HIT TYPE SCROLL ***")
            
            await browser.close()
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(debug_network_capture())
