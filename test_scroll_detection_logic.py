#!/usr/bin/env python3
"""
Test scroll detection logic with actual captured GA4 request
"""

import sys
import os

# Add the backend directory to the Python path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine

def test_scroll_detection_logic():
    print("🔍 DEBUG: Testing Scroll Detection Logic")
    print("=" * 70)
    
    # Initialize the audit engine
    engine = AdvancedAnalyticsAuditEngine(db=None)
    
    # Test with the actual captured GA4 request URL
    test_url = "https://analytics.google.com/g/collect?v=2&tid=G-8M2EZ2RRX7&gtm=45je5ad0v883335764za200zb77277617zd77277617&en=scroll&epn.percent_scrolled=90"
    
    print(f"Testing URL: {test_url}")
    
    # Extract parameters
    params = engine._extract_params(test_url)
    print(f"Extracted params: {params}")
    
    # Test scroll detection methods
    print(f"\nTesting _is_scroll_beacon:")
    is_scroll_beacon = engine._is_scroll_beacon(params)
    print(f"Result: {is_scroll_beacon}")
    
    print(f"\nTesting _is_gtm_scroll_event:")
    is_gtm_scroll = engine._is_gtm_scroll_event(params)
    print(f"Result: {is_gtm_scroll}")
    
    print(f"\nTesting _extract_scroll_percent:")
    scroll_percent = engine._extract_scroll_percent(params)
    print(f"Result: {scroll_percent}")
    
    print(f"\nTesting _contains_scroll_data:")
    contains_scroll = engine._contains_scroll_data(str(params))
    print(f"Result: {contains_scroll}")
    
    # Test with a simpler GA4 scroll URL
    simple_url = "https://analytics.google.com/g/collect?en=scroll&epn.percent_scrolled=90"
    simple_params = engine._extract_params(simple_url)
    print(f"\n\nTesting with simpler URL: {simple_url}")
    print(f"Simple params: {simple_params}")
    
    print(f"\nTesting _is_scroll_beacon with simple params:")
    is_scroll_beacon_simple = engine._is_scroll_beacon(simple_params)
    print(f"Result: {is_scroll_beacon_simple}")
    
    print(f"\nTesting _is_gtm_scroll_event with simple params:")
    is_gtm_scroll_simple = engine._is_gtm_scroll_event(simple_params)
    print(f"Result: {is_gtm_scroll_simple}")

if __name__ == "__main__":
    test_scroll_detection_logic()
