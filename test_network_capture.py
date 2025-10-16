#!/usr/bin/env python3
"""
Test script to debug network request capture during scroll simulation
"""

import asyncio
from playwright.async_api import async_playwright
import json

async def test_network_capture():
    print("🔍 DEBUG: Network Capture Test")
    print("=" * 60)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    
    captured_requests = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        
        # Set up request listener
        async def on_request(request):
            url_str = request.url
            if any(pattern in url_str for pattern in ['google-analytics.com', 'analytics.google.com', 'googletagmanager.com', 'gtm']):
                captured_requests.append({
                    'url': url_str,
                    'method': request.method,
                    'timestamp': asyncio.get_event_loop().time()
                })
                print(f"DEBUG: Captured GA request - {request.method} {url_str[:100]}...")
        
        page.on("request", on_request)
        
        print("DEBUG: Navigating to page...")
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        await page.wait_for_timeout(5000)  # Wait for initial load
        
        print(f"DEBUG: Initial requests captured: {len(captured_requests)}")
        
        # Get page height
        page_height = await page.evaluate("document.body.scrollHeight")
        print(f"DEBUG: Page height: {page_height}px")
        
        # Test different scroll methods
        print("\nDEBUG: Testing scroll method 1 - window.scrollTo")
        await page.evaluate("window.scrollTo(0, Math.floor(document.body.scrollHeight * 0.5))")
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: Requests after scroll method 1: {len(captured_requests)}")
        
        print("\nDEBUG: Testing scroll method 2 - dispatchEvent")
        await page.evaluate("""
            const scrollEvent = new Event('scroll', { bubbles: true });
            window.dispatchEvent(scrollEvent);
            document.dispatchEvent(scrollEvent);
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: Requests after scroll method 2: {len(captured_requests)}")
        
        print("\nDEBUG: Testing scroll method 3 - trigger scroll listener")
        await page.evaluate("""
            // Try to trigger any scroll listeners
            const event = new Event('scroll', { bubbles: true });
            window.dispatchEvent(event);
            
            // Also try wheel event
            const wheelEvent = new WheelEvent('wheel', { bubbles: true, deltaY: 100 });
            window.dispatchEvent(wheelEvent);
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: Requests after scroll method 3: {len(captured_requests)}")
        
        # Test method 4 - Simulate actual user scroll behavior
        print("\nDEBUG: Testing scroll method 4 - Simulate user scroll behavior")
        await page.evaluate("""
            (() => {
                // Simulate gradual scrolling like a real user
                let currentScroll = 0;
                const maxScroll = document.body.scrollHeight - window.innerHeight;
                const scrollStep = maxScroll / 10; // 10 steps
                
                const scrollInterval = setInterval(() => {
                    currentScroll += scrollStep;
                    if (currentScroll >= maxScroll) {
                        clearInterval(scrollInterval);
                        return;
                    }
                    window.scrollTo(0, currentScroll);
                }, 100);
                
                // Clear after 2 seconds
                setTimeout(() => clearInterval(scrollInterval), 2000);
            })()
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: Requests after scroll method 4: {len(captured_requests)}")
        
        # Test method 5 - Try to trigger scroll events manually
        print("\nDEBUG: Testing scroll method 5 - Manual scroll event triggering")
        await page.evaluate("""
            (() => {
                // Try to find and trigger any scroll listeners
                const scrollTo90Percent = Math.floor(document.body.scrollHeight * 0.9);
                window.scrollTo(0, scrollTo90Percent);
                
                // Wait a bit then trigger events
                setTimeout(() => {
                    // Trigger scroll event
                    const scrollEvent = new Event('scroll', { bubbles: true });
                    window.dispatchEvent(scrollEvent);
                    
                    // Try to trigger any GA4 scroll tracking
                    if (window.gtag) {
                        try {
                            window.gtag('event', 'scroll', {
                                'percent_scrolled': 90
                            });
                        } catch (e) {
                            console.log('gtag scroll event failed:', e);
                        }
                    }
                    
                    // Try dataLayer push
                    if (window.dataLayer) {
                        try {
                            window.dataLayer.push({
                                'event': 'scroll',
                                'percent_scrolled': 90
                            });
                        } catch (e) {
                            console.log('dataLayer scroll event failed:', e);
                        }
                    }
                }, 500);
            })()
        """)
        await page.wait_for_timeout(3000)
        
        print(f"DEBUG: Requests after scroll method 5: {len(captured_requests)}")
        
        # Check if there are any scroll-related scripts
        print("\nDEBUG: Checking for scroll-related scripts...")
        scroll_scripts = await page.evaluate("""
            (() => {
                const scripts = Array.from(document.querySelectorAll('script'));
                return scripts.filter(script => 
                    script.textContent && (
                        script.textContent.includes('scroll') || 
                        script.textContent.includes('percent_scrolled') ||
                        script.textContent.includes('gtm.scrollThreshold')
                    )
                ).map(script => script.textContent.substring(0, 200));
            })()
        """)
        
        print(f"DEBUG: Found {len(scroll_scripts)} scroll-related scripts")
        for i, script in enumerate(scroll_scripts):
            print(f"  Script {i+1}: {script}...")
        
        # Check for GTM scroll configuration
        print("\nDEBUG: Checking for GTM scroll configuration...")
        gtm_config = await page.evaluate("""
            (() => {
                if (window.google_tag_manager) {
                    return Object.keys(window.google_tag_manager);
                }
                return [];
            })()
        """)
        print(f"DEBUG: GTM keys: {gtm_config}")
        
        # Check for GA4 configuration
        print("\nDEBUG: Checking for GA4 configuration...")
        ga4_config = await page.evaluate("""
            (() => {
                if (window.gtag) {
                    return 'gtag function exists';
                }
                if (window.dataLayer) {
                    return window.dataLayer.slice(0, 5);
                }
                return 'No GA4 found';
            })()
        """)
        print(f"DEBUG: GA4 config: {ga4_config}")
        
        await browser.close()
    
    print(f"\n📊 FINAL RESULTS:")
    print(f"Total requests captured: {len(captured_requests)}")
    
    if captured_requests:
        print("\nCaptured requests:")
        for i, req in enumerate(captured_requests):
            print(f"  {i+1}. {req['method']} {req['url'][:100]}...")
    else:
        print("❌ No GA requests captured during scroll simulation")

if __name__ == "__main__":
    asyncio.run(test_network_capture())
