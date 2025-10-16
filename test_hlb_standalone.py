#!/usr/bin/env python3
"""
Test standalone scroll logic engine on HLB website
"""

import asyncio
import sys
import os

# Add the scroll_logic directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'scroll_logic'))

from scroll_logic.scroll_depth_analyzer import ScrollDepthAnalyzer

async def test_hlb_with_standalone_engine():
    print("🔍 DEBUG: Testing HLB Website with Standalone Scroll Logic Engine")
    print("=" * 70)
    
    url = "https://www.hlb.com.my/en/personal-banking/home.html"
    print(f"Testing URL: {url}")
    print("Using standalone scroll_depth_analyzer.py")
    
    try:
        # Initialize the standalone scroll analyzer
        analyzer = ScrollDepthAnalyzer(url, debug=True)
        
        # Run the analysis
        await analyzer.analyze_scroll()
        
        # Get the results
        results = analyzer._analyze_results()
        
        print(f"\n📊 STANDALONE SCROLL LOGIC RESULTS:")
        print(f"Total scroll events detected: {results.get('total_scroll_events', 0)}")
        print(f"Adobe Analytics events: {results.get('adobe_events', 0)}")
        print(f"GTM/GA4 events: {results.get('gtm_events', 0)}")
        print(f"WebSDK events: {results.get('websdk_events', 0)}")
        
        if results.get('scroll_events'):
            print(f"\nScroll Events Details:")
            for i, event in enumerate(results['scroll_events'], 1):
                print(f"  {i}. Platform: {event.get('platform', 'Unknown')}")
                print(f"     URL: {event.get('url', 'N/A')[:100]}...")
                print(f"     Scroll %: {event.get('scroll_percent', 'N/A')}")
                print(f"     Detection Method: {event.get('detection_method', 'N/A')}")
                print()
        
        if results.get('detection_methods'):
            print(f"Detection Methods Used: {results['detection_methods']}")
        
        # Determine overall result
        if results.get('total_scroll_events', 0) > 0:
            print(f"\n✅ SUCCESS: Scroll depth tracking detected by standalone engine!")
        else:
            print(f"\n❌ FAILED: No scroll depth tracking detected by standalone engine")
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_hlb_with_standalone_engine())
