#!/usr/bin/env python3
"""
Citibank Singapore specific form validation test
Targets hidden forms and application flows
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.form_validation_service import FormValidationService
from services.audit_logger import AuditLogger

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def citibank_form_test():
    """Citibank Singapore specific form test"""
    
    print("🏦 Citibank Singapore Form Validation Test")
    print("=" * 50)
    
    # Initialize services
    form_validator = FormValidationService()
    audit_logger = AuditLogger("citibank_test_session")
    
    test_url = "https://www.citibank.com.sg/"
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        
        try:
            print(f"🌐 Navigating to: {test_url}")
            await page.goto(test_url, wait_until="load")
            await page.wait_for_timeout(5000)
            
            # Check for application links and forms
            print(f"\n🔍 CHECKING FOR APPLICATION LINKS:")
            print("-" * 40)
            
            # Look for application links
            application_links = await page.evaluate("""
                () => {
                    const links = document.querySelectorAll('a[href*="apply"], a[href*="application"], a[href*="sign"], a[href*="register"]');
                    const results = [];
                    links.forEach((link, index) => {
                        results.push({
                            index: index,
                            text: link.textContent.trim(),
                            href: link.href,
                            visible: link.offsetParent !== null
                        });
                    });
                    return results;
                }
            """)
            
            print(f"   Found {len(application_links)} application-related links:")
            for link in application_links[:10]:  # Show first 10
                print(f"      {link['index']}: {link['text']} -> {link['href']}")
                print(f"         Visible: {link['visible']}")
            
            # Try to click on application links to reveal forms
            if application_links:
                print(f"\n🖱️  CLICKING APPLICATION LINKS TO REVEAL FORMS:")
                print("-" * 50)
                
                for i, link in enumerate(application_links[:3]):  # Try first 3 links
                    try:
                        print(f"   Clicking link {i}: {link['text']}")
                        await page.click(f'a[href*="apply"]:nth-of-type({i+1})')
                        await page.wait_for_timeout(2000)
                        
                        # Check for forms after click
                        forms_after_click = await page.evaluate("""
                            () => {
                                const forms = document.querySelectorAll('form');
                                return forms.length;
                            }
                        """)
                        print(f"      Forms after click: {forms_after_click}")
                        
                        # Check for visible forms
                        visible_forms = await page.evaluate("""
                            () => {
                                const forms = document.querySelectorAll('form');
                                let visibleCount = 0;
                                forms.forEach(form => {
                                    if (form.offsetParent !== null) {
                                        visibleCount++;
                                    }
                                });
                                return visibleCount;
                            }
                        """)
                        print(f"      Visible forms: {visible_forms}")
                        
                    except Exception as e:
                        print(f"      Error clicking link {i}: {e}")
            
            # Check for forms in modals or overlays
            print(f"\n🔍 CHECKING FOR MODAL/OVERLAY FORMS:")
            print("-" * 40)
            
            # Look for modal forms
            modal_forms = await page.evaluate("""
                () => {
                    const modals = document.querySelectorAll('[role="dialog"], .modal, .overlay, .popup');
                    const results = [];
                    modals.forEach((modal, index) => {
                        const forms = modal.querySelectorAll('form');
                        if (forms.length > 0) {
                            results.push({
                                index: index,
                                modalType: modal.tagName,
                                className: modal.className,
                                formCount: forms.length,
                                visible: modal.offsetParent !== null
                            });
                        }
                    });
                    return results;
                }
            """)
            
            print(f"   Found {len(modal_forms)} modals with forms:")
            for modal in modal_forms:
                print(f"      Modal {modal['index']}: {modal['modalType']}")
                print(f"         Class: {modal['className']}")
                print(f"         Forms: {modal['formCount']}")
                print(f"         Visible: {modal['visible']}")
            
            # Try to trigger form visibility by interacting with elements
            print(f"\n🖱️  TRYING TO TRIGGER FORM VISIBILITY:")
            print("-" * 45)
            
            # Click on various elements that might reveal forms
            trigger_elements = [
                'button[type="submit"]',
                'a[href*="apply"]',
                'a[href*="sign"]',
                '.btn',
                '.button',
                '[data-toggle="modal"]',
                '[data-target*="modal"]'
            ]
            
            for selector in trigger_elements:
                try:
                    elements = await page.query_selector_all(selector)
                    if elements:
                        print(f"   Found {len(elements)} elements matching '{selector}'")
                        # Click the first visible element
                        for element in elements:
                            if await element.is_visible():
                                print(f"      Clicking visible element: {selector}")
                                await element.click()
                                await page.wait_for_timeout(1000)
                                break
                except Exception as e:
                    print(f"      Error with selector '{selector}': {e}")
            
            # Final form count after all interactions
            final_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    const results = {
                        total: forms.length,
                        visible: 0,
                        hidden: 0,
                        details: []
                    };
                    
                    forms.forEach((form, index) => {
                        const visible = form.offsetParent !== null;
                        if (visible) results.visible++;
                        else results.hidden++;
                        
                        results.details.push({
                            index: index,
                            id: form.id || `form-${index}`,
                            action: form.action || '',
                            method: form.method || 'GET',
                            visible: visible,
                            fieldCount: form.querySelectorAll('input, select, textarea').length
                        });
                    });
                    
                    return results;
                }
            """)
            
            print(f"\n📊 FINAL FORM ANALYSIS:")
            print(f"   Total forms: {final_forms['total']}")
            print(f"   Visible forms: {final_forms['visible']}")
            print(f"   Hidden forms: {final_forms['hidden']}")
            
            if final_forms['details']:
                print(f"\n📝 FORM DETAILS:")
                for form in final_forms['details']:
                    print(f"   Form {form['index']}: {form['id']}")
                    print(f"      Action: {form['action']}")
                    print(f"      Method: {form['method']}")
                    print(f"      Visible: {form['visible']}")
                    print(f"      Fields: {form['fieldCount']}")
            
            # Run form validation on all forms (including hidden ones)
            print(f"\n🧪 RUNNING COMPREHENSIVE FORM VALIDATION:")
            print("-" * 50)
            
            # Override the form detection to include hidden forms
            analytics_events = []
            
            # Manually detect all forms including hidden ones
            all_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    const results = [];
                    forms.forEach((form, index) => {
                        results.push({
                            selector: `form:nth-of-type(${index + 1})`,
                            id: form.id || `form-${index}`,
                            visible: form.offsetParent !== null,
                            fieldCount: form.querySelectorAll('input, select, textarea').length
                        });
                    });
                    return results;
                }
            """)
            
            print(f"   Detected {len(all_forms)} forms for validation:")
            for form in all_forms:
                print(f"      {form['id']} - Fields: {form['fieldCount']}, Visible: {form['visible']}")
            
            # Run validation on each form
            validation_results = []
            for i, form in enumerate(all_forms):
                try:
                    print(f"\n   Testing Form {i+1}: {form['id']}")
                    
                    # Try to interact with the form
                    form_element = await page.query_selector(form['selector'])
                    if form_element:
                        # Check if form has input fields
                        inputs = await form_element.query_selector_all('input, select, textarea')
                        if inputs:
                            print(f"      Found {len(inputs)} input fields")
                            
                            # Try to fill the first text input
                            for input_elem in inputs:
                                input_type = await input_elem.get_attribute('type')
                                if input_type in ['text', 'email', 'tel', 'password']:
                                    try:
                                        await input_elem.fill('test@example.com')
                                        print(f"      Filled input field: {input_type}")
                                        break
                                    except Exception as e:
                                        print(f"      Could not fill input: {e}")
                        
                        # Try to submit the form
                        try:
                            submit_button = await form_element.query_selector('button[type="submit"], input[type="submit"]')
                            if submit_button:
                                await submit_button.click()
                                print(f"      Clicked submit button")
                                await page.wait_for_timeout(1000)
                        except Exception as e:
                            print(f"      Could not submit form: {e}")
                    
                except Exception as e:
                    print(f"      Error testing form {i+1}: {e}")
            
            # Run the actual form validation
            validation_result = await form_validator.run_comprehensive_form_validation(page, analytics_events)
            
            print(f"\n📊 VALIDATION RESULTS:")
            print(f"   Status: {validation_result.get('status', 'UNKNOWN')}")
            print(f"   Forms detected: {validation_result.get('forms_detected', 0)}")
            print(f"   Scenarios tested: {validation_result.get('scenarios_tested', 0)}")
            print(f"   Scenarios passed: {validation_result.get('scenarios_passed', 0)}")
            print(f"   Scenarios failed: {validation_result.get('scenarios_failed', 0)}")
            
            # Display detailed results
            if validation_result.get('validation_results'):
                print(f"\n📋 DETAILED VALIDATION RESULTS:")
                for i, result in enumerate(validation_result['validation_results'], 1):
                    print(f"   {i}. {result.get('scenario', 'Unknown')}")
                    print(f"      Status: {result.get('status', 'UNKNOWN')}")
                    print(f"      Evidence: {result.get('evidence', 'None')}")
            
            print(f"\n✅ Citibank form validation test completed!")
            
        except Exception as e:
            print(f"❌ Error during test: {e}")
            logger.error(f"Test error: {e}")
        
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(citibank_form_test())
