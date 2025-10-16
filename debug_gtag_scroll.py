#!/usr/bin/env python3
"""
Comprehensive test to debug why gtag scroll events aren't being captured
"""

import asyncio
from playwright.async_api import async_playwright
import json

async def debug_gtag_scroll():
    print("🔍 DEBUG: Comprehensive GA4 Scroll Event Test")
    print("=" * 60)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    
    captured_requests = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        
        # Set up comprehensive request listener
        async def on_request(request):
            url_str = request.url
            if any(pattern in url_str for pattern in ['google-analytics.com', 'analytics.google.com', 'googletagmanager.com', 'gtm']):
                captured_requests.append({
                    'url': url_str,
                    'method': request.method,
                    'timestamp': asyncio.get_event_loop().time(),
                    'post_data': request.post_data
                })
                print(f"DEBUG: Captured GA request - {request.method} {url_str[:100]}...")
                if request.post_data:
                    print(f"DEBUG: POST data: {request.post_data[:200]}...")
        
        page.on("request", on_request)
        
        print("DEBUG: Navigating to page...")
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(5000)  # Wait for initial load
        
        print(f"DEBUG: Initial requests captured: {len(captured_requests)}")
        
        # Check if gtag is available
        gtag_available = await page.evaluate("typeof window.gtag !== 'undefined'")
        print(f"DEBUG: gtag available: {gtag_available}")
        
        if gtag_available:
            # Test direct gtag scroll event
            print("\nDEBUG: Testing direct gtag scroll event...")
            await page.evaluate("""
                window.gtag('event', 'scroll', {
                    'percent_scrolled': 90
                });
            """)
            await page.wait_for_timeout(3000)
            
            print(f"DEBUG: Requests after direct gtag call: {len(captured_requests)}")
            
            # Test dataLayer push
            print("\nDEBUG: Testing dataLayer push...")
            await page.evaluate("""
                if (window.dataLayer) {
                    window.dataLayer.push({
                        'event': 'scroll',
                        'percent_scrolled': 90
                    });
                }
            """)
            await page.wait_for_timeout(3000)
            
            print(f"DEBUG: Requests after dataLayer push: {len(captured_requests)}")
            
            # Test with scroll position
            print("\nDEBUG: Testing gtag with scroll position...")
            await page.evaluate("""
                window.scrollTo(0, Math.floor(document.body.scrollHeight * 0.9));
                setTimeout(() => {
                    window.gtag('event', 'scroll', {
                        'percent_scrolled': 90
                    });
                }, 500);
            """)
            await page.wait_for_timeout(3000)
            
            print(f"DEBUG: Requests after scroll + gtag: {len(captured_requests)}")
            
            # Check GA4 configuration
            print("\nDEBUG: Checking GA4 configuration...")
            ga4_config = await page.evaluate("""
                (() => {
                    const config = {};
                    if (window.gtag) config.gtag = 'available';
                    if (window.dataLayer) config.dataLayer = window.dataLayer.length;
                    if (window.google_tag_manager) config.gtm = Object.keys(window.google_tag_manager);
                    return config;
                })()
            """)
            print(f"DEBUG: GA4 config: {ga4_config}")
            
            # Check for scroll tracking configuration
            print("\nDEBUG: Checking for scroll tracking configuration...")
            scroll_config = await page.evaluate("""
                (() => {
                    const config = {};
                    // Check for GTM scroll triggers
                    if (window.google_tag_manager) {
                        const gtm = window.google_tag_manager;
                        for (let key in gtm) {
                            if (key !== 'dataLayer' && gtm[key] && gtm[key].macro) {
                                const macro = gtm[key].macro;
                                if (macro && macro.scrollDepthThreshold) {
                                    config.scrollThreshold = macro.scrollDepthThreshold;
                                }
                            }
                        }
                    }
                    return config;
                })()
            """)
            print(f"DEBUG: Scroll config: {scroll_config}")
            
        else:
            print("❌ gtag not available - cannot test scroll events")
        
        await browser.close()
    
    print(f"\n📊 FINAL RESULTS:")
    print(f"Total requests captured: {len(captured_requests)}")
    
    if captured_requests:
        print("\nCaptured requests:")
        for i, req in enumerate(captured_requests):
            print(f"  {i+1}. {req['method']} {req['url'][:100]}...")
            if req['post_data']:
                print(f"      POST: {req['post_data'][:100]}...")
    else:
        print("❌ No GA requests captured")

if __name__ == "__main__":
    asyncio.run(debug_gtag_scroll())
