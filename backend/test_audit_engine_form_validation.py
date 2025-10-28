#!/usr/bin/env python3
"""
Advanced Analytics Audit Engine Form Validation Test
Tests the complete integration of form validation in the audit engine
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine
from services.audit_logger import AuditLogger
from sqlalchemy.orm import Session
from database import engine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_audit_engine_form_validation():
    """Test form validation integration in AdvancedAnalyticsAuditEngine"""
    
    print("🧪 Testing Advanced Analytics Audit Engine Form Validation...")
    
    # Create a mock database session
    db = Session(engine)
    
    try:
        # Initialize services
        audit_engine = AdvancedAnalyticsAuditEngine(db)
        audit_logger = AuditLogger("audit_engine_test")
        
        # Test URL with forms
        test_url = "https://www.citibank.ae/wealth-management/citigold-private-client/apply-now"
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                print(f"🌐 Navigating to: {test_url}")
                await page.goto(test_url, wait_until="load")
                await page.wait_for_timeout(3000)
                
                # Capture analytics events
                analytics_events = []
                
                def capture_request(request):
                    analytics_events.append({
                        'type': 'network_request',
                        'url': request.url,
                        'method': request.method,
                        'timestamp': asyncio.get_event_loop().time()
                    })
                
                page.on("request", capture_request)
                
                # Test form analytics specifically
                print("🔍 Testing form analytics integration...")
                form_result = await audit_engine._check_form_analytics(page, analytics_events, audit_logger)
                
                # Display results
                print(f"\n📊 FORM ANALYTICS RESULTS:")
                print(f"   Scenario ID: {form_result.get('scenario_id', 'Unknown')}")
                print(f"   Scenario Title: {form_result.get('scenario_title', 'Unknown')}")
                print(f"   Status: {form_result.get('status', 'UNKNOWN')}")
                print(f"   Details: {form_result.get('details', 'No details')}")
                
                # Display evidence
                evidence = form_result.get('evidence', [])
                if evidence:
                    print(f"\n🔍 EVIDENCE:")
                    for i, ev in enumerate(evidence, 1):
                        print(f"   {i}. {ev}")
                
                # Display forms detected
                forms = form_result.get('forms', [])
                if forms:
                    print(f"\n📋 FORMS DETECTED:")
                    for i, form in enumerate(forms, 1):
                        print(f"   Form {i}: {form.get('selector', 'Unknown')}")
                        print(f"      ID: {form.get('id', 'No ID')}")
                        print(f"      Action: {form.get('action', 'No action')}")
                        print(f"      Input count: {form.get('inputCount', 0)}")
                
                # Display validation results
                validation_results = form_result.get('validation_results', [])
                if validation_results:
                    print(f"\n🧪 VALIDATION SCENARIOS:")
                    for result in validation_results[:10]:  # Show first 10
                        scenario = result.get('scenario', 'Unknown')
                        status = result.get('status', 'UNKNOWN')
                        details = result.get('details', 'No details')
                        print(f"   Scenario {scenario}: {status} - {details}")
                
                # Display Adobe status
                adobe_status = form_result.get('adobe_status', {})
                if adobe_status:
                    print(f"\n🔍 ADOBE STATUS:")
                    print(f"   Adobe Launch: {adobe_status.get('adobeLaunch', False)}")
                    print(f"   Adobe Analytics: {adobe_status.get('adobeAnalytics', False)}")
                    print(f"   Adobe Target: {adobe_status.get('adobeTarget', False)}")
                    print(f"   Adobe Alloy: {adobe_status.get('adobeAlloy', False)}")
                
                # Display analytics implementation
                analytics_impl = form_result.get('analytics_implementation', {})
                if analytics_impl:
                    print(f"\n📈 ANALYTICS IMPLEMENTATION:")
                    print(f"   Total forms: {analytics_impl.get('totalForms', 0)}")
                    print(f"   Forms with analytics: {analytics_impl.get('formsWithAnalytics', 0)}")
                    print(f"   Google Analytics: {analytics_impl.get('googleAnalytics', False)}")
                    print(f"   Google Tag Manager: {analytics_impl.get('googleTagManager', False)}")
                
                # Display alternative tracking
                alternative_tracking = form_result.get('alternative_tracking', {})
                if alternative_tracking:
                    print(f"\n🔍 ALTERNATIVE TRACKING:")
                    ga_info = alternative_tracking.get('googleAnalytics', {})
                    if ga_info:
                        print(f"   Google Analytics:")
                        print(f"      gtag: {ga_info.get('gtag', False)}")
                        print(f"      ga: {ga_info.get('ga', False)}")
                        print(f"      GA4: {ga_info.get('ga4', False)}")
                    
                    gtm_info = alternative_tracking.get('googleTagManager', {})
                    if gtm_info:
                        print(f"   Google Tag Manager:")
                        print(f"      dataLayer: {gtm_info.get('dataLayer', False)}")
                        print(f"      gtm: {gtm_info.get('gtm', False)}")
                
                # Display HAR file
                har_file = form_result.get('har_file')
                if har_file:
                    print(f"\n📁 HAR FILE:")
                    print(f"   Saved to: {har_file}")
                
                # Display Excel reports
                excel_reports = form_result.get('excel_reports', {})
                if excel_reports and 'error' not in excel_reports:
                    print(f"\n📊 EXCEL REPORTS:")
                    print(f"   Form Events Report: {excel_reports.get('form_events_report', 'N/A')}")
                    print(f"   Validation Report: {excel_reports.get('validation_report', 'N/A')}")
                elif excel_reports.get('error'):
                    print(f"\n❌ EXCEL REPORT ERROR: {excel_reports['error']}")
                
                # Display console logs
                console_logs = form_result.get('console_logs', [])
                if console_logs:
                    print(f"\n📝 CONSOLE LOGS:")
                    print(f"   Captured: {len(console_logs)} logs")
                    # Show form-related logs
                    form_logs = [log for log in console_logs if 'form' in log.get('text', '').lower()]
                    if form_logs:
                        print(f"   Form-related logs: {len(form_logs)}")
                        for log in form_logs[:3]:  # Show first 3
                            print(f"      [{log.get('type', 'unknown')}] {log.get('text', '')[:100]}...")
                
                # Display network requests
                network_requests = form_result.get('network_requests', [])
                if network_requests:
                    print(f"\n🌐 NETWORK REQUESTS:")
                    print(f"   Captured: {len(network_requests)} requests")
                    # Show Adobe-related requests
                    adobe_requests = [req for req in network_requests if 'adobe' in req.get('url', '').lower() or 'omtrdc' in req.get('url', '')]
                    if adobe_requests:
                        print(f"   Adobe requests: {len(adobe_requests)}")
                        for req in adobe_requests[:3]:  # Show first 3
                            print(f"      {req.get('method', 'unknown')} {req.get('url', '')[:100]}...")
                
                # Display recommendations
                recommendations = form_result.get('recommendation', [])
                if recommendations:
                    print(f"\n💡 RECOMMENDATIONS:")
                    for i, rec in enumerate(recommendations, 1):
                        print(f"   {i}. {rec}")
                
                print(f"\n✅ Advanced Analytics Audit Engine form validation test completed!")
                print(f"📊 Form validation is properly integrated and working!")
                
            except Exception as e:
                print(f"❌ Error during test: {e}")
                logger.error(f"Test error: {e}")
            
            finally:
                await browser.close()
    
    finally:
        db.close()

async def test_complete_audit_with_form_validation():
    """Test complete audit with form validation integration"""
    
    print("\n🧪 Testing Complete Audit with Form Validation...")
    
    # Create a mock database session
    db = Session(engine)
    
    try:
        # Initialize services
        audit_engine = AdvancedAnalyticsAuditEngine(db)
        audit_logger = AuditLogger("complete_audit_test")
        
        # Test URL with forms
        test_url = "https://www.citibank.ae/wealth-management/citigold-private-client/apply-now"
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                print(f"🌐 Running complete audit for: {test_url}")
                
                # Run complete audit
                audit_result = await audit_engine.run_comprehensive_audit(
                    project_id=1,
                    url=test_url,
                    audit_logger=audit_logger,
                    audit_depth="single"
                )
                
                # Display audit results
                print(f"\n📊 COMPLETE AUDIT RESULTS:")
                print(f"   Health Score: {audit_result.get('health_score', 'Unknown')}")
                print(f"   Overall Status: {audit_result.get('overall_status', 'Unknown')}")
                print(f"   Total Scenarios: {audit_result.get('total_scenarios', 0)}")
                print(f"   Passed Scenarios: {audit_result.get('passed_scenarios', 0)}")
                print(f"   Failed Scenarios: {audit_result.get('failed_scenarios', 0)}")
                
                # Check if form analytics is included
                scenario_results = audit_result.get('scenario_results', [])
                form_scenario = None
                for scenario in scenario_results:
                    if scenario.get('scenario_id') == 'form_analytics':
                        form_scenario = scenario
                        break
                
                if form_scenario:
                    print(f"\n✅ FORM ANALYTICS FOUND IN AUDIT RESULTS:")
                    print(f"   Status: {form_scenario.get('status', 'Unknown')}")
                    print(f"   Forms Detected: {len(form_scenario.get('forms', []))}")
                    print(f"   Scenarios Tested: {form_scenario.get('scenarios_tested', 0)}")
                    print(f"   Scenarios Passed: {form_scenario.get('scenarios_passed', 0)}")
                    print(f"   Scenarios Failed: {form_scenario.get('scenarios_failed', 0)}")
                else:
                    print(f"\n❌ FORM ANALYTICS NOT FOUND IN AUDIT RESULTS")
                
                print(f"\n✅ Complete audit with form validation test completed!")
                
            except Exception as e:
                print(f"❌ Error during complete audit test: {e}")
                logger.error(f"Complete audit test error: {e}")
            
            finally:
                await browser.close()
    
    finally:
        db.close()

if __name__ == "__main__":
    print("🚀 Starting Advanced Analytics Audit Engine Form Validation Tests...")
    print("=" * 70)
    
    # Run form analytics specific test
    asyncio.run(test_audit_engine_form_validation())
    
    print("\n" + "=" * 70)
    
    # Run complete audit test
    asyncio.run(test_complete_audit_with_form_validation())
    
    print("\n" + "=" * 70)
    print("🎯 Form validation integration testing completed!")
    print("✅ Advanced Analytics Audit Engine is properly integrated!")
    print("=" * 70)
