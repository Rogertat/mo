#!/usr/bin/env python3
"""
Test script for form validation integration
Tests the integration of FormValidationService with the audit engine
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.form_validation_service import FormValidationService
from services.audit_logger import AuditLogger

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_form_validation_integration():
    """Test the form validation integration"""
    
    print("🧪 Testing Form Validation Integration...")
    
    # Initialize services
    form_validator = FormValidationService()
    audit_logger = AuditLogger("test_session")
    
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
            
            # Run form validation
            print("🔍 Running comprehensive form validation...")
            validation_result = await form_validator.run_comprehensive_form_validation(page, analytics_events)
            
            # Display results
            print("\n📊 VALIDATION RESULTS:")
            print(f"   Status: {validation_result.get('status', 'UNKNOWN')}")
            print(f"   Forms detected: {validation_result.get('forms_detected', 0)}")
            print(f"   Scenarios tested: {validation_result.get('scenarios_tested', 0)}")
            print(f"   Scenarios passed: {validation_result.get('scenarios_passed', 0)}")
            print(f"   Scenarios failed: {validation_result.get('scenarios_failed', 0)}")
            
            # Display Adobe status
            adobe_status = validation_result.get('adobe_status', {})
            if adobe_status:
                print(f"\n🔍 ADOBE STATUS:")
                print(f"   Adobe Launch: {adobe_status.get('adobeLaunch', False)}")
                print(f"   Adobe Analytics: {adobe_status.get('adobeAnalytics', False)}")
                print(f"   Adobe Target: {adobe_status.get('adobeTarget', False)}")
                print(f"   Adobe Alloy: {adobe_status.get('adobeAlloy', False)}")
            
            # Display analytics implementation
            analytics_impl = validation_result.get('analytics_implementation', {})
            if analytics_impl:
                print(f"\n📈 ANALYTICS IMPLEMENTATION:")
                print(f"   Total forms: {analytics_impl.get('totalForms', 0)}")
                print(f"   Forms with analytics: {analytics_impl.get('formsWithAnalytics', 0)}")
                print(f"   Google Analytics: {analytics_impl.get('googleAnalytics', False)}")
                print(f"   Google Tag Manager: {analytics_impl.get('googleTagManager', False)}")
            
            # Display alternative tracking detection
            alternative_tracking = validation_result.get('alternative_tracking', {})
            if alternative_tracking:
                print(f"\n🔍 ALTERNATIVE TRACKING DETECTION:")
                ga_info = alternative_tracking.get('googleAnalytics', {})
                if ga_info:
                    print(f"   Google Analytics:")
                    print(f"      gtag: {ga_info.get('gtag', False)}")
                    print(f"      ga: {ga_info.get('ga', False)}")
                    print(f"      GA4: {ga_info.get('ga4', False)}")
                    print(f"      Universal: {ga_info.get('universal', False)}")
                    print(f"      Classic: {ga_info.get('classic', False)}")
                
                gtm_info = alternative_tracking.get('googleTagManager', {})
                if gtm_info:
                    print(f"   Google Tag Manager:")
                    print(f"      dataLayer: {gtm_info.get('dataLayer', False)}")
                    print(f"      gtm: {gtm_info.get('gtm', False)}")
                
                fb_info = alternative_tracking.get('facebookPixel', {})
                if fb_info:
                    print(f"   Facebook Pixel:")
                    print(f"      fbq: {fb_info.get('fbq', False)}")
                
                other_info = alternative_tracking.get('otherTracking', {})
                if other_info:
                    print(f"   Other Tracking:")
                    for platform, status in other_info.items():
                        if status:
                            print(f"      {platform}: {status}")
            
            # Display tracking requests analysis
            tracking_requests = validation_result.get('tracking_requests', {})
            if tracking_requests:
                print(f"\n🌐 TRACKING REQUESTS ANALYSIS:")
                for platform, requests in tracking_requests.items():
                    if requests:
                        print(f"   {platform.replace('_', ' ').title()}: {len(requests)} requests")
            
            # Display Excel reports
            excel_reports = validation_result.get('excel_reports', {})
            if excel_reports and 'error' not in excel_reports:
                print(f"\n📊 EXCEL REPORTS GENERATED:")
                print(f"   Form Events Report: {excel_reports.get('form_events_report', 'N/A')}")
                print(f"   Validation Report: {excel_reports.get('validation_report', 'N/A')}")
            elif excel_reports.get('error'):
                print(f"\n❌ EXCEL REPORT ERROR: {excel_reports['error']}")
            
            # Display HAR file info
            har_file = validation_result.get('har_file')
            if har_file:
                print(f"\n📁 HAR FILE:")
                print(f"   Saved to: {har_file}")
            
            # Display console logs count
            console_logs = validation_result.get('console_logs', [])
            if console_logs:
                print(f"\n📝 CONSOLE LOGS:")
                print(f"   Captured: {len(console_logs)} logs")
                # Show form-related logs
                form_logs = [log for log in console_logs if 'form' in log.get('text', '').lower()]
                if form_logs:
                    print(f"   Form-related logs: {len(form_logs)}")
                    for log in form_logs[:3]:  # Show first 3
                        print(f"      [{log.get('type', 'unknown')}] {log.get('text', '')[:100]}...")
            
            # Display network requests count
            network_requests = validation_result.get('network_requests', [])
            if network_requests:
                print(f"\n🌐 NETWORK REQUESTS:")
                print(f"   Captured: {len(network_requests)} requests")
                # Show Adobe-related requests
                adobe_requests = [req for req in network_requests if 'adobe' in req.get('url', '').lower() or 'omtrdc' in req.get('url', '')]
                if adobe_requests:
                    print(f"   Adobe requests: {len(adobe_requests)}")
                    for req in adobe_requests[:3]:  # Show first 3
                        print(f"      {req.get('method', 'unknown')} {req.get('url', '')[:100]}...")
            
            # Display form details
            forms = validation_result.get('forms', [])
            if forms:
                print(f"\n📋 FORMS DETECTED:")
                for i, form in enumerate(forms, 1):
                    print(f"   Form {i}: {form.get('selector', 'Unknown')}")
                    print(f"      ID: {form.get('id', 'No ID')}")
                    print(f"      Action: {form.get('action', 'No action')}")
                    print(f"      Input count: {form.get('inputCount', 0)}")
            
            # Display validation scenarios
            validation_results = validation_result.get('validation_results', [])
            if validation_results:
                print(f"\n🧪 VALIDATION SCENARIOS:")
                for result in validation_results[:10]:  # Show first 10
                    scenario = result.get('scenario', 'Unknown')
                    status = result.get('status', 'UNKNOWN')
                    details = result.get('details', 'No details')
                    print(f"   Scenario {scenario}: {status} - {details}")
            
            # Display recommendations
            recommendations = form_validator._generate_form_recommendations(validation_results)
            if recommendations:
                print(f"\n💡 RECOMMENDATIONS:")
                for i, rec in enumerate(recommendations, 1):
                    print(f"   {i}. {rec}")
            
            print(f"\n✅ Enhanced form validation integration test completed successfully!")
            
        except Exception as e:
            print(f"❌ Error during test: {e}")
            logger.error(f"Test error: {e}")
        
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(test_form_validation_integration())
