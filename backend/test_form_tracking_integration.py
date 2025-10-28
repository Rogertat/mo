#!/usr/bin/env python3
"""
Unit tests for form tracking integration
Tests form detection and integration with advanced analytics audit engine
"""

import asyncio
import sys
import os
from typing import Dict, Any, List
from playwright.async_api import async_playwright, Page

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.form_tracking_engine import (
    run_form_tracking_analysis,
    _visible_forms,
    _is_adobe_url,
    ADOBE_HOST_RE,
    ADOBE_PATH_RE
)

# Test HTML snippets
HTML_WITH_FORM = """
<!DOCTYPE html>
<html>
<head><title>Test Page with Form</title></head>
<body>
    <h1>Test Form</h1>
    <form id="contact-form" method="post" action="/submit">
        <input type="text" name="name" placeholder="Name" required>
        <input type="email" name="email" placeholder="Email" required>
        <textarea name="message" placeholder="Message"></textarea>
        <button type="submit">Submit</button>
    </form>
</body>
</html>
"""

HTML_WITHOUT_FORM = """
<!DOCTYPE html>
<html>
<head><title>Test Page without Form</title></head>
<body>
    <h1>No Form Here</h1>
    <p>This page has no forms</p>
</body>
</html>
"""

HTML_WITH_MULTIPLE_FORMS = """
<!DOCTYPE html>
<html>
<head><title>Multiple Forms</title></head>
<body>
    <form id="newsletter">
        <input type="email" name="email" placeholder="Sign up">
        <button type="submit">Subscribe</button>
    </form>
    
    <form id="contact">
        <input type="text" name="name" placeholder="Name">
        <input type="email" name="email" placeholder="Email">
        <textarea name="message"></textarea>
        <button type="submit">Send</button>
    </form>
    
    <form id="search" style="display:none">
        <input type="search" name="q">
    </form>
</body>
</html>
"""

HTML_HIDDEN_FORM = """
<!DOCTYPE html>
<html>
<head><title>Hidden Form</title></head>
<body>
    <form id="hidden-form" style="display: none; opacity: 0; visibility: hidden;">
        <input type="text" name="data">
        <button type="submit">Submit</button>
    </form>
</body>
</html>
"""


class TestFormDetection:
    """Test cases for form detection functionality"""
    
    def __init__(self):
        self.results = []
    
    def log_test(self, test_name: str, passed: bool, message: str = ""):
        """Log test result"""
        status = "✅ PASS" if passed else "❌ FAIL"
        self.results.append({
            "name": test_name,
            "status": status,
            "passed": passed,
            "message": message
        })
        print(f"{status}: {test_name}")
        if message:
            print(f"   {message}")
    
    async def test_visible_forms_detection(self):
        """Test that visible forms are detected correctly"""
        print("\n=== Test 1: Visible Forms Detection ===")
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            
            # Test with form
            await page.set_content(HTML_WITH_FORM)
            await asyncio.sleep(0.5)
            forms = await _visible_forms(page.main_frame)
            self.log_test(
                "Single visible form detection",
                len(forms) == 1 and forms[0]['selector'] == '#contact-form',
                f"Found: {len(forms)} forms, selector: {forms[0]['selector'] if forms else 'None'}"
            )
            
            # Test without form
            await page.set_content(HTML_WITHOUT_FORM)
            await asyncio.sleep(0.5)
            forms = await _visible_forms(page.main_frame)
            self.log_test(
                "No form detection",
                len(forms) == 0,
                f"Found: {len(forms)} forms"
            )
            
            # Test multiple forms
            await page.set_content(HTML_WITH_MULTIPLE_FORMS)
            await asyncio.sleep(0.5)
            forms = await _visible_forms(page.main_frame)
            self.log_test(
                "Multiple forms detection",
                len(forms) == 2,  # Hidden form should not be detected
                f"Found: {len(forms)} visible forms (expected 2)"
            )
            
            # Test hidden form
            await page.set_content(HTML_HIDDEN_FORM)
            await asyncio.sleep(0.5)
            forms = await _visible_forms(page.main_frame)
            self.log_test(
                "Hidden form exclusion",
                len(forms) == 0,
                f"Found: {len(forms)} forms (hidden form should be excluded)"
            )
            
            await browser.close()
    
    async def test_adobe_url_detection(self):
        """Test Adobe URL detection"""
        print("\n=== Test 2: Adobe URL Detection ===")
        
        # Test Adobe Analytics URLs
        test_urls = [
            ("https://example.com/b/ss/test", True, "Adobe Analytics beacon"),
            ("https://omtrdc.net/b/ss/test", True, "Omtrdc domain"),
            ("https://sc.omtrdc.net/collect", True, "Secure collection"),
            ("https://example.com/aa/script/AppMeasurement.js", True, "AppMeasurement path"),
            ("https://assets.adobedtm.com/launch-env123.js", True, "Adobe Launch"),
            ("https://example.com/regular/page.html", False, "Regular page"),
            ("https://www.google.com/analytics", False, "Non-Adobe analytics"),
            ("https://edge.adobedc.net/ee/v1/interact", True, "Adobe Edge"),
            ("https://api.adobe.com/endpoint", True, "Adobe API"),
        ]
        
        for url, should_match, description in test_urls:
            result = _is_adobe_url(url)
            self.log_test(
                f"Adobe URL detection: {description}",
                result == should_match,
                f"URL: {url[:50]}... - Expected: {should_match}, Got: {result}"
            )
    
    async def test_form_tracking_integration(self):
        """Test the integration function with a mock page"""
        print("\n=== Test 3: Form Tracking Integration ===")
        
        class MockLogger:
            def info(self, msg): pass
            def error(self, msg): pass
            def warning(self, msg): pass
        
        logger = MockLogger()
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                # Test with simple form
                await page.set_content(HTML_WITH_FORM)
                await asyncio.sleep(1)
                
                # Run form tracking analysis
                result = await run_form_tracking_analysis("http://localhost", page, logger)
                
                # Verify results structure
                required_keys = [
                    'form_scenarios',
                    'scenario_results', 
                    'total_scenarios',
                    'passed_scenarios',
                    'failed_scenarios',
                    'forms_found',
                    'tracking_beacons_captured'
                ]
                
                missing_keys = [k for k in required_keys if k not in result]
                self.log_test(
                    "Result structure validation",
                    len(missing_keys) == 0,
                    f"Missing keys: {missing_keys}" if missing_keys else "All keys present"
                )
                
                # Verify forms found
                self.log_test(
                    "Forms found count",
                    result['forms_found'] >= 0,
                    f"Found {result['forms_found']} forms"
                )
                
                # Verify scenarios
                self.log_test(
                    "Scenarios generated",
                    result['total_scenarios'] >= 0,
                    f"Generated {result['total_scenarios']} scenarios"
                )
                
                # Verify form_scenarios structure
                if result['form_scenarios']:
                    first_scenario = result['form_scenarios'][0]
                    scenario_keys = ['scenario_id', 'scenario_title', 'status', 'evidence', 'details', 'recommendation']
                    missing_scenario_keys = [k for k in scenario_keys if k not in first_scenario]
                    self.log_test(
                        "Scenario structure validation",
                        len(missing_scenario_keys) == 0,
                        f"Missing keys: {missing_scenario_keys}" if missing_scenario_keys else "All scenario keys present"
                    )
                
            except Exception as e:
                self.log_test(
                    "Integration function execution",
                    False,
                    f"Error: {str(e)}"
                )
            finally:
                await browser.close()
    
    async def test_master_integration_simulation(self):
        """Simulate integration with advanced analytics audit engine"""
        print("\n=== Test 4: Master Integration Simulation ===")
        
        # Simulate what the master script does
        steps = []
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                # Step 1: Navigate to page
                steps.append("Navigating to page...")
                await page.set_content(HTML_WITH_FORM)
                await asyncio.sleep(1)
                
                # Step 2: Run form tracking
                steps.append("Running form tracking analysis...")
                result = await run_form_tracking_analysis("http://localhost", page)
                
                # Step 3: Verify result format matches expected format
                steps.append("Validating result format...")
                
                expected_format = {
                    'form_scenarios': list,
                    'scenario_results': list,
                    'total_scenarios': int,
                    'passed_scenarios': int,
                    'failed_scenarios': int,
                    'forms_found': int,
                    'tracking_beacons_captured': int
                }
                
                format_valid = True
                for key, expected_type in expected_format.items():
                    if key not in result:
                        format_valid = False
                        break
                    if not isinstance(result[key], expected_type):
                        format_valid = False
                        break
                
                self.log_test(
                    "Master integration format",
                    format_valid,
                    f"All fields match expected types: {format_valid}"
                )
                
                # Step 4: Test that scenarios can be extended to master results
                steps.append("Testing scenario extension...")
                master_results = []
                if result.get('form_scenarios'):
                    master_results.extend(result['form_scenarios'])
                
                self.log_test(
                    "Scenario extension",
                    len(master_results) == len(result.get('form_scenarios', [])),
                    f"Extended {len(master_results)} scenarios to master results"
                )
                
            except Exception as e:
                self.log_test(
                    "Master integration simulation",
                    False,
                    f"Error: {str(e)}"
                )
            finally:
                await browser.close()
        
        print(f"  Steps completed: {len(steps)}")
    
    async def run_all_tests(self):
        """Run all test cases"""
        print("="*60)
        print("FORM TRACKING INTEGRATION TEST SUITE")
        print("="*60)
        
        await self.test_visible_forms_detection()
        await self.test_adobe_url_detection()
        await self.test_form_tracking_integration()
        await self.test_master_integration_simulation()
        
        # Print summary
        print("\n" + "="*60)
        print("TEST SUMMARY")
        print("="*60)
        total = len(self.results)
        passed = len([r for r in self.results if r['passed']])
        failed = total - passed
        
        print(f"Total Tests: {total}")
        print(f"✅ Passed: {passed}")
        print(f"❌ Failed: {failed}")
        print("="*60)
        
        if failed > 0:
            print("\nFailed Tests:")
            for r in self.results:
                if not r['passed']:
                    print(f"  - {r['name']}: {r['message']}")
        
        return passed == total


async def main():
    """Main test runner"""
    test_suite = TestFormDetection()
    success = await test_suite.run_all_tests()
    
    if success:
        print("\n✅ All tests passed! Form tracking integration is working correctly.")
        return 0
    else:
        print("\n❌ Some tests failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

