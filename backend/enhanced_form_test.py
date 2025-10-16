#!/usr/bin/env python3
"""
Enhanced form detection and validation test for Citibank Singapore
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.form_validation_service import FormValidationService
from services.audit_logger import AuditLogger

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def enhanced_form_test():
    """Enhanced form detection test with detailed analysis"""
    
    print("🔍 Enhanced Form Detection Test for Citibank Singapore")
    print("=" * 60)
    
    # Initialize services
    form_validator = FormValidationService()
    audit_logger = AuditLogger("enhanced_test_session")
    
    test_url = "https://www.citibank.com.sg/"
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        
        try:
            print(f"🌐 Navigating to: {test_url}")
            await page.goto(test_url, wait_until="load")
            await page.wait_for_timeout(5000)  # Wait longer for dynamic content
            
            # Enhanced form detection
            print("\n🔍 ENHANCED FORM DETECTION:")
            print("-" * 40)
            
            # Check for all possible form elements
            form_elements = await page.evaluate("""
                () => {
                    const results = {
                        forms: [],
                        inputs: [],
                        buttons: [],
                        selects: [],
                        textareas: []
                    };
                    
                    // Check for <form> elements
                    const forms = document.querySelectorAll('form');
                    forms.forEach((form, index) => {
                        results.forms.push({
                            index: index,
                            id: form.id || `form-${index}`,
                            name: form.name || '',
                            action: form.action || '',
                            method: form.method || 'GET',
                            className: form.className || '',
                            visible: form.offsetParent !== null,
                            hidden: form.style.display === 'none' || form.style.visibility === 'hidden',
                            fieldCount: form.querySelectorAll('input, select, textarea').length,
                            innerHTML: form.innerHTML.substring(0, 200) + '...'
                        });
                    });
                    
                    // Check for input elements (even outside forms)
                    const inputs = document.querySelectorAll('input');
                    inputs.forEach((input, index) => {
                        results.inputs.push({
                            index: index,
                            type: input.type || 'text',
                            id: input.id || `input-${index}`,
                            name: input.name || '',
                            placeholder: input.placeholder || '',
                            visible: input.offsetParent !== null,
                            form: input.form ? input.form.id || 'unnamed-form' : 'no-form'
                        });
                    });
                    
                    // Check for buttons
                    const buttons = document.querySelectorAll('button, input[type="submit"], input[type="button"]');
                    buttons.forEach((button, index) => {
                        results.buttons.push({
                            index: index,
                            type: button.type || 'button',
                            text: button.textContent?.trim() || button.value || '',
                            id: button.id || `button-${index}`,
                            className: button.className || '',
                            visible: button.offsetParent !== null,
                            form: button.form ? button.form.id || 'unnamed-form' : 'no-form'
                        });
                    });
                    
                    // Check for select elements
                    const selects = document.querySelectorAll('select');
                    selects.forEach((select, index) => {
                        results.selects.push({
                            index: index,
                            id: select.id || `select-${index}`,
                            name: select.name || '',
                            visible: select.offsetParent !== null,
                            form: select.form ? select.form.id || 'unnamed-form' : 'no-form',
                            optionCount: select.options.length
                        });
                    });
                    
                    // Check for textarea elements
                    const textareas = document.querySelectorAll('textarea');
                    textareas.forEach((textarea, index) => {
                        results.textareas.push({
                            index: index,
                            id: textarea.id || `textarea-${index}`,
                            name: textarea.name || '',
                            placeholder: textarea.placeholder || '',
                            visible: textarea.offsetParent !== null,
                            form: textarea.form ? textarea.form.id || 'unnamed-form' : 'no-form'
                        });
                    });
                    
                    return results;
                }
            """)
            
            print(f"📋 FORM ELEMENTS FOUND:")
            print(f"   <form> tags: {len(form_elements['forms'])}")
            print(f"   <input> elements: {len(form_elements['inputs'])}")
            print(f"   <button> elements: {len(form_elements['buttons'])}")
            print(f"   <select> elements: {len(form_elements['selects'])}")
            print(f"   <textarea> elements: {len(form_elements['textareas'])}")
            
            # Display form details
            if form_elements['forms']:
                print(f"\n📝 FORM DETAILS:")
                for form in form_elements['forms']:
                    print(f"   Form {form['index']}: {form['id']}")
                    print(f"      Action: {form['action']}")
                    print(f"      Method: {form['method']}")
                    print(f"      Visible: {form['visible']}")
                    print(f"      Hidden: {form['hidden']}")
                    print(f"      Fields: {form['fieldCount']}")
                    print(f"      HTML: {form['innerHTML']}")
            
            # Display input details
            if form_elements['inputs']:
                print(f"\n🔤 INPUT DETAILS:")
                for input_elem in form_elements['inputs'][:10]:  # Show first 10
                    print(f"   Input {input_elem['index']}: {input_elem['type']}")
                    print(f"      ID: {input_elem['id']}")
                    print(f"      Name: {input_elem['name']}")
                    print(f"      Placeholder: {input_elem['placeholder']}")
                    print(f"      Visible: {input_elem['visible']}")
                    print(f"      Form: {input_elem['form']}")
            
            # Display button details
            if form_elements['buttons']:
                print(f"\n🔘 BUTTON DETAILS:")
                for button in form_elements['buttons'][:10]:  # Show first 10
                    print(f"   Button {button['index']}: {button['type']}")
                    print(f"      Text: {button['text']}")
                    print(f"      ID: {button['id']}")
                    print(f"      Visible: {button['visible']}")
                    print(f"      Form: {button['form']}")
            
            # Check for dynamic forms (loaded via JavaScript)
            print(f"\n🔄 CHECKING FOR DYNAMIC FORMS:")
            await page.wait_for_timeout(3000)  # Wait for any dynamic content
            
            # Re-check for forms after waiting
            dynamic_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    return forms.length;
                }
            """)
            print(f"   Forms after dynamic load: {dynamic_forms}")
            
            # Check for application forms or sign-up forms
            print(f"\n🔍 CHECKING FOR APPLICATION/SIGN-UP FORMS:")
            application_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    const applicationForms = [];
                    forms.forEach((form, index) => {
                        const formText = form.textContent.toLowerCase();
                        if (formText.includes('apply') || formText.includes('sign') || 
                            formText.includes('register') || formText.includes('application')) {
                            applicationForms.push({
                                index: index,
                                id: form.id || `form-${index}`,
                                text: formText.substring(0, 100) + '...',
                                action: form.action || '',
                                method: form.method || 'GET'
                            });
                        }
                    });
                    return applicationForms;
                }
            """)
            
            if application_forms:
                print(f"   Found {len(application_forms)} application-related forms:")
                for form in application_forms:
                    print(f"      Form {form['index']}: {form['id']}")
                    print(f"         Action: {form['action']}")
                    print(f"         Text: {form['text']}")
            else:
                print("   No application forms found")
            
            # Check for hidden forms or forms in modals
            print(f"\n🔍 CHECKING FOR HIDDEN/MODAL FORMS:")
            hidden_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    const hiddenForms = [];
                    forms.forEach((form, index) => {
                        const style = window.getComputedStyle(form);
                        if (style.display === 'none' || style.visibility === 'hidden' || 
                            form.offsetParent === null) {
                            hiddenForms.push({
                                index: index,
                                id: form.id || `form-${index}`,
                                display: style.display,
                                visibility: style.visibility,
                                offsetParent: form.offsetParent === null
                            });
                        }
                    });
                    return hiddenForms;
                }
            """)
            
            if hidden_forms:
                print(f"   Found {len(hidden_forms)} hidden forms:")
                for form in hidden_forms:
                    print(f"      Form {form['index']}: {form['id']}")
                    print(f"         Display: {form['display']}")
                    print(f"         Visibility: {form['visibility']}")
            else:
                print("   No hidden forms found")
            
            # Run the actual form validation
            print(f"\n🧪 RUNNING FORM VALIDATION:")
            print("-" * 40)
            
            analytics_events = []
            validation_result = await form_validator.run_comprehensive_form_validation(page, analytics_events)
            
            print(f"📊 VALIDATION RESULTS:")
            print(f"   Status: {validation_result.get('status', 'UNKNOWN')}")
            print(f"   Forms detected: {validation_result.get('forms_detected', 0)}")
            print(f"   Scenarios tested: {validation_result.get('scenarios_tested', 0)}")
            print(f"   Scenarios passed: {validation_result.get('scenarios_passed', 0)}")
            print(f"   Scenarios failed: {validation_result.get('scenarios_failed', 0)}")
            
            # Display recommendations
            recommendations = form_validator._generate_form_recommendations(
                validation_result.get('validation_results', [])
            )
            if recommendations:
                print(f"\n💡 RECOMMENDATIONS:")
                for i, rec in enumerate(recommendations, 1):
                    print(f"   {i}. {rec}")
            
            print(f"\n✅ Enhanced form detection test completed!")
            
        except Exception as e:
            print(f"❌ Error during test: {e}")
            logger.error(f"Test error: {e}")
        
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(enhanced_form_test())
