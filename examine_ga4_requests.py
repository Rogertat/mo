#!/usr/bin/env python3
"""
Test to examine the actual GA4 collect requests for scroll events
"""

import asyncio
from playwright.async_api import async_playwright
import json
import urllib.parse

async def examine_ga4_requests():
    print("🔍 DEBUG: Examining GA4 Collect Requests")
    print("=" * 60)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    
    ga4_requests = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        
        # Set up request listener specifically for GA4 collect requests
        async def on_request(request):
            url_str = request.url
            if 'analytics.google.com/g/collect' in url_str:
                ga4_requests.append({
                    'url': url_str,
                    'method': request.method,
                    'timestamp': asyncio.get_event_loop().time(),
                    'post_data': request.post_data
                })
                print(f"DEBUG: GA4 collect request - {request.method}")
                print(f"DEBUG: URL: {url_str}")
                if request.post_data:
                    print(f"DEBUG: POST data: {request.post_data}")
                print("---")
        
        page.on("request", on_request)
        
        print("DEBUG: Navigating to page...")
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(5000)  # Wait for initial load
        
        print(f"DEBUG: Initial GA4 requests: {len(ga4_requests)}")
        
        # Test different scroll event approaches
        print("\nDEBUG: Testing gtag scroll event...")
        await page.evaluate("""
            window.gtag('event', 'scroll', {
                'percent_scrolled': 90
            });
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: GA4 requests after gtag scroll: {len(ga4_requests)}")
        
        # Test with different event names
        print("\nDEBUG: Testing gtag with different event names...")
        await page.evaluate("""
            window.gtag('event', 'scroll_depth', {
                'percent_scrolled': 90
            });
            window.gtag('event', 'page_scroll', {
                'percent_scrolled': 90
            });
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: GA4 requests after different event names: {len(ga4_requests)}")
        
        # Test manual scroll simulation
        print("\nDEBUG: Testing manual scroll simulation...")
        await page.evaluate("""
            // Simulate actual scrolling
            let currentScroll = 0;
            const maxScroll = document.body.scrollHeight - window.innerHeight;
            const scrollStep = maxScroll / 5;
            
            const scrollInterval = setInterval(() => {
                currentScroll += scrollStep;
                if (currentScroll >= maxScroll) {
                    clearInterval(scrollInterval);
                    return;
                }
                window.scrollTo(0, currentScroll);
            }, 200);
            
            setTimeout(() => clearInterval(scrollInterval), 2000);
        """)
        await page.wait_for_timeout(5000)
        
        print(f"DEBUG: GA4 requests after manual scroll: {len(ga4_requests)}")
        
        # Check if there are any scroll-related configurations
        print("\nDEBUG: Checking for scroll tracking setup...")
        scroll_setup = await page.evaluate("""
            (() => {
                const setup = {};
                
                // Check for scroll tracking in GTM
                if (window.google_tag_manager) {
                    const gtm = window.google_tag_manager;
                    for (let key in gtm) {
                        if (key !== 'dataLayer' && gtm[key]) {
                            const container = gtm[key];
                            if (container.macro && container.macro.scrollDepthThreshold) {
                                setup.scrollThreshold = container.macro.scrollDepthThreshold;
                            }
                        }
                    }
                }
                
                // Check for scroll events in dataLayer
                if (window.dataLayer) {
                    const scrollEvents = window.dataLayer.filter(event => 
                        event.event && event.event.includes('scroll')
                    );
                    setup.scrollEventsInDataLayer = scrollEvents.length;
                }
                
                // Check for scroll listeners
                setup.scrollListeners = document.addEventListener ? 'available' : 'not available';
                
                return setup;
            })()
        """)
        print(f"DEBUG: Scroll setup: {scroll_setup}")
        
        await browser.close()
    
    print(f"\n📊 FINAL RESULTS:")
    print(f"Total GA4 collect requests: {len(ga4_requests)}")
    
    if ga4_requests:
        print("\nGA4 collect requests:")
        for i, req in enumerate(ga4_requests):
            print(f"  {i+1}. {req['method']} {req['url']}")
            if req['post_data']:
                # Parse the POST data to see what events are being sent
                try:
                    if req['post_data'].startswith('v='):
                        # URL encoded data
                        parsed = urllib.parse.parse_qs(req['post_data'])
                        if 'en' in parsed:
                            print(f"      Event: {parsed['en'][0]}")
                        if 'epn.percent_scrolled' in parsed:
                            print(f"      Scroll %: {parsed['epn.percent_scrolled'][0]}")
                    else:
                        # JSON data
                        parsed = json.loads(req['post_data'])
                        if 'en' in parsed:
                            print(f"      Event: {parsed['en']}")
                        if 'epn' in parsed and 'percent_scrolled' in parsed['epn']:
                            print(f"      Scroll %: {parsed['epn']['percent_scrolled']}")
                except Exception as e:
                    print(f"      Could not parse POST data: {e}")
    else:
        print("❌ No GA4 collect requests captured")

if __name__ == "__main__":
    asyncio.run(examine_ga4_requests())
