#!/usr/bin/env python3
"""
Debug Citibank UAE Form Detection
Analyze why forms aren't being detected on the Citigold Private Client page
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.form_validation_service import FormValidationService
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine
from services.audit_logger import AuditLogger
from sqlalchemy.orm import Session
from database import engine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def debug_citibank_form_detection():
    """Debug form detection on Citibank UAE page"""
    
    print("🔍 DEBUGGING CITIBANK UAE FORM DETECTION")
    print("=" * 60)
    
    # Create database session
    db = Session(engine)
    
    try:
        # Initialize services
        form_validator = FormValidationService()
        audit_engine = AdvancedAnalyticsAuditEngine(db)
        audit_logger = AuditLogger("citibank_debug")
        
        test_url = "https://www.citibank.ae/wealth-management/citigold-private-client/apply-now"
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()
            
            try:
                print(f"🌐 Navigating to: {test_url}")
                await page.goto(test_url, wait_until="load")
                await page.wait_for_timeout(5000)  # Wait for page to fully load
                
                # Step 1: Basic form detection
                print("\n📋 STEP 1: BASIC FORM DETECTION")
                print("-" * 40)
                
                # Check all form elements
                forms_basic = await page.evaluate("""
                    () => {
                        const forms = document.querySelectorAll('form');
                        return Array.from(forms).map((form, index) => ({
                            index: index + 1,
                            id: form.id || 'no-id',
                            className: form.className || 'no-class',
                            action: form.action || 'no-action',
                            method: form.method || 'GET',
                            visible: !!(form.offsetWidth || form.offsetHeight),
                            hidden: form.style.display === 'none' || form.style.visibility === 'hidden',
                            opacity: form.style.opacity,
                            position: form.style.position,
                            zIndex: form.style.zIndex,
                            inputCount: form.querySelectorAll('input, textarea, select, button').length,
                            inputTypes: Array.from(form.querySelectorAll('input')).map(i => i.type || i.tagName),
                            hasSubmitButton: !!form.querySelector('button[type="submit"], input[type="submit"]'),
                            innerHTML: form.innerHTML.substring(0, 200) + '...'
                        }));
                    }
                """)
                
                print(f"Found {len(forms_basic)} form elements:")
                for form in forms_basic:
                    print(f"  Form {form['index']}:")
                    print(f"    ID: {form['id']}")
                    print(f"    Class: {form['className']}")
                    print(f"    Action: {form['action']}")
                    print(f"    Method: {form['method']}")
                    print(f"    Visible: {form['visible']}")
                    print(f"    Hidden: {form['hidden']}")
                    print(f"    Opacity: {form['opacity']}")
                    print(f"    Input Count: {form['inputCount']}")
                    print(f"    Has Submit: {form['hasSubmitButton']}")
                    print(f"    Input Types: {form['inputTypes']}")
                    print(f"    HTML Preview: {form['innerHTML']}")
                    print()
                
                # Step 2: Enhanced form detection (including hidden forms)
                print("\n📋 STEP 2: ENHANCED FORM DETECTION")
                print("-" * 40)
                
                enhanced_forms = await page.evaluate("""
                    () => {
                        // Look for all possible form-like elements
                        const selectors = [
                            'form',
                            '[role="form"]',
                            '.form',
                            '.application-form',
                            '.contact-form',
                            '.registration-form',
                            '.application',
                            '.apply-form',
                            '.signup-form',
                            '.enquiry-form',
                            '.request-form',
                            '.booking-form',
                            '.appointment-form',
                            '.client-form',
                            '.private-client-form',
                            '.citigold-form',
                            '.wealth-form',
                            '.investment-form',
                            '.account-form',
                            '.service-form',
                            '.product-form',
                            '.offer-form',
                            '.promotion-form',
                            '.welcome-form',
                            '.reward-form',
                            '.bonus-form',
                            '.gift-form',
                            '.benefit-form',
                            '.privilege-form',
                            '.exclusive-form',
                            '.premium-form',
                            '.vip-form',
                            '.private-form',
                            '.client-application',
                            '.account-opening',
                            '.service-request',
                            '.product-application',
                            '.offer-application',
                            '.promotion-application',
                            '.welcome-application',
                            '.reward-application',
                            '.bonus-application',
                            '.gift-application',
                            '.benefit-application',
                            '.privilege-application',
                            '.exclusive-application',
                            '.premium-application',
                            '.vip-application',
                            '.private-application',
                            'div[data-form]',
                            'div[data-application]',
                            'div[data-apply]',
                            'div[data-signup]',
                            'div[data-registration]',
                            'div[data-enquiry]',
                            'div[data-request]',
                            'div[data-booking]',
                            'div[data-appointment]',
                            'div[data-client]',
                            'div[data-private]',
                            'div[data-wealth]',
                            'div[data-investment]',
                            'div[data-account]',
                            'div[data-service]',
                            'div[data-product]',
                            'div[data-offer]',
                            'div[data-promotion]',
                            'div[data-welcome]',
                            'div[data-reward]',
                            'div[data-bonus]',
                            'div[data-gift]',
                            'div[data-benefit]',
                            'div[data-privilege]',
                            'div[data-exclusive]',
                            'div[data-premium]',
                            'div[data-vip]'
                        ];
                        
                        const foundElements = [];
                        
                        selectors.forEach(selector => {
                            try {
                                const elements = document.querySelectorAll(selector);
                                elements.forEach((element, index) => {
                                    const inputs = element.querySelectorAll('input, textarea, select, button');
                                    if (inputs.length > 0) {
                                        foundElements.push({
                                            selector: selector,
                                            index: index + 1,
                                            tagName: element.tagName,
                                            id: element.id || 'no-id',
                                            className: element.className || 'no-class',
                                            inputCount: inputs.length,
                                            inputTypes: Array.from(inputs).map(i => i.type || i.tagName),
                                            visible: !!(element.offsetWidth || element.offsetHeight),
                                            hidden: element.style.display === 'none' || element.style.visibility === 'hidden',
                                            opacity: element.style.opacity,
                                            position: element.style.position,
                                            zIndex: element.style.zIndex,
                                            innerHTML: element.innerHTML.substring(0, 300) + '...',
                                            textContent: element.textContent.substring(0, 100) + '...'
                                        });
                                    }
                                });
                            } catch(e) {
                                // Skip invalid selectors
                            }
                        });
                        
                        return foundElements;
                    }
                """)
                
                print(f"Found {len(enhanced_forms)} form-like elements:")
                for i, form in enumerate(enhanced_forms, 1):
                    print(f"  Element {i}:")
                    print(f"    Selector: {form['selector']}")
                    print(f"    Tag: {form['tagName']}")
                    print(f"    ID: {form['id']}")
                    print(f"    Class: {form['className']}")
                    print(f"    Input Count: {form['inputCount']}")
                    print(f"    Visible: {form['visible']}")
                    print(f"    Hidden: {form['hidden']}")
                    print(f"    Input Types: {form['inputTypes']}")
                    print(f"    Text Content: {form['textContent']}")
                    print(f"    HTML Preview: {form['innerHTML']}")
                    print()
                
                # Step 3: Check for dynamic forms loaded via JavaScript
                print("\n📋 STEP 3: DYNAMIC FORM DETECTION")
                print("-" * 40)
                
                # Wait for potential dynamic content
                await page.wait_for_timeout(3000)
                
                # Check for forms that might be loaded dynamically
                dynamic_forms = await page.evaluate("""
                    () => {
                        // Check for forms that might be loaded after page load
                        const forms = document.querySelectorAll('form');
                        const formData = [];
                        
                        forms.forEach((form, index) => {
                            const rect = form.getBoundingClientRect();
                            const style = window.getComputedStyle(form);
                            
                            formData.push({
                                index: index + 1,
                                id: form.id || 'no-id',
                                className: form.className || 'no-class',
                                action: form.action || 'no-action',
                                method: form.method || 'GET',
                                visible: !!(form.offsetWidth || form.offsetHeight),
                                hidden: style.display === 'none' || style.visibility === 'hidden',
                                opacity: style.opacity,
                                position: style.position,
                                zIndex: style.zIndex,
                                rect: {
                                    top: rect.top,
                                    left: rect.left,
                                    width: rect.width,
                                    height: rect.height
                                },
                                inputCount: form.querySelectorAll('input, textarea, select, button').length,
                                inputTypes: Array.from(form.querySelectorAll('input')).map(i => i.type || i.tagName),
                                hasSubmitButton: !!form.querySelector('button[type="submit"], input[type="submit"]'),
                                parentElement: form.parentElement ? form.parentElement.tagName + (form.parentElement.className ? '.' + form.parentElement.className : '') : 'none',
                                innerHTML: form.innerHTML.substring(0, 500) + '...'
                            });
                        });
                        
                        return formData;
                    }
                """)
                
                print(f"Dynamic forms after wait: {len(dynamic_forms)}")
                for form in dynamic_forms:
                    print(f"  Form {form['index']}:")
                    print(f"    ID: {form['id']}")
                    print(f"    Class: {form['className']}")
                    print(f"    Action: {form['action']}")
                    print(f"    Visible: {form['visible']}")
                    print(f"    Hidden: {form['hidden']}")
                    print(f"    Opacity: {form['opacity']}")
                    print(f"    Position: {form['position']}")
                    print(f"    Z-Index: {form['zIndex']}")
                    print(f"    Rect: {form['rect']}")
                    print(f"    Input Count: {form['inputCount']}")
                    print(f"    Parent: {form['parentElement']}")
                    print(f"    HTML Preview: {form['innerHTML']}")
                    print()
                
                # Step 4: Test form validation service directly
                print("\n📋 STEP 4: FORM VALIDATION SERVICE TEST")
                print("-" * 40)
                
                try:
                    # Test the form validation service directly
                    validation_result = await form_validator.run_comprehensive_form_validation(page, [])
                    
                    print(f"Form Validation Service Results:")
                    print(f"  Status: {validation_result.get('status', 'Unknown')}")
                    print(f"  Message: {validation_result.get('message', 'No message')}")
                    print(f"  Forms Detected: {validation_result.get('forms_detected', 0)}")
                    print(f"  Scenarios Tested: {validation_result.get('scenarios_tested', 0)}")
                    print(f"  Scenarios Passed: {validation_result.get('scenarios_passed', 0)}")
                    print(f"  Scenarios Failed: {validation_result.get('scenarios_failed', 0)}")
                    
                    forms = validation_result.get('forms', [])
                    if forms:
                        print(f"  Forms Found by Service:")
                        for i, form in enumerate(forms, 1):
                            print(f"    Form {i}: {form}")
                    else:
                        print(f"  No forms found by service")
                    
                except Exception as e:
                    print(f"  Error in form validation service: {e}")
                
                # Step 5: Test audit engine form analytics
                print("\n📋 STEP 5: AUDIT ENGINE FORM ANALYTICS TEST")
                print("-" * 40)
                
                try:
                    # Test the audit engine form analytics
                    form_analytics_result = await audit_engine._check_form_analytics(page, [], audit_logger)
                    
                    print(f"Audit Engine Form Analytics Results:")
                    print(f"  Scenario ID: {form_analytics_result.get('scenario_id', 'Unknown')}")
                    print(f"  Status: {form_analytics_result.get('status', 'Unknown')}")
                    print(f"  Details: {form_analytics_result.get('details', 'No details')}")
                    
                    evidence = form_analytics_result.get('evidence', [])
                    if evidence:
                        print(f"  Evidence:")
                        for i, ev in enumerate(evidence, 1):
                            print(f"    {i}. {ev}")
                    
                    forms = form_analytics_result.get('forms', [])
                    if forms:
                        print(f"  Forms Found by Audit Engine:")
                        for i, form in enumerate(forms, 1):
                            print(f"    Form {i}: {form}")
                    else:
                        print(f"  No forms found by audit engine")
                    
                except Exception as e:
                    print(f"  Error in audit engine form analytics: {e}")
                
                # Step 6: Check for specific Citibank form patterns
                print("\n📋 STEP 6: CITIBANK-SPECIFIC FORM PATTERNS")
                print("-" * 40)
                
                citibank_patterns = await page.evaluate("""
                    () => {
                        const patterns = [
                            'citigold',
                            'private client',
                            'apply',
                            'application',
                            'registration',
                            'enquiry',
                            'contact',
                            'request',
                            'booking',
                            'appointment',
                            'welcome',
                            'reward',
                            'bonus',
                            'gift',
                            'benefit',
                            'privilege',
                            'exclusive',
                            'premium',
                            'vip',
                            'wealth',
                            'investment',
                            'account',
                            'service',
                            'product',
                            'offer',
                            'promotion'
                        ];
                        
                        const foundElements = [];
                        
                        patterns.forEach(pattern => {
                            // Search in text content
                            const textElements = Array.from(document.querySelectorAll('*')).filter(el => 
                                el.textContent && el.textContent.toLowerCase().includes(pattern.toLowerCase())
                            );
                            
                            textElements.forEach(el => {
                                const inputs = el.querySelectorAll('input, textarea, select, button');
                                if (inputs.length > 0) {
                                    foundElements.push({
                                        pattern: pattern,
                                        element: el.tagName,
                                        id: el.id || 'no-id',
                                        className: el.className || 'no-class',
                                        textContent: el.textContent.substring(0, 100) + '...',
                                        inputCount: inputs.length,
                                        inputTypes: Array.from(inputs).map(i => i.type || i.tagName)
                                    });
                                }
                            });
                            
                            // Search in attributes
                            const attrElements = document.querySelectorAll(`[id*="${pattern}"], [class*="${pattern}"], [data-*="${pattern}"]`);
                            attrElements.forEach(el => {
                                const inputs = el.querySelectorAll('input, textarea, select, button');
                                if (inputs.length > 0) {
                                    foundElements.push({
                                        pattern: pattern,
                                        element: el.tagName,
                                        id: el.id || 'no-id',
                                        className: el.className || 'no-class',
                                        textContent: el.textContent.substring(0, 100) + '...',
                                        inputCount: inputs.length,
                                        inputTypes: Array.from(inputs).map(i => i.type || i.tagName)
                                    });
                                }
                            });
                        });
                        
                        return foundElements;
                    }
                """)
                
                print(f"Found {len(citibank_patterns)} elements matching Citibank patterns:")
                for i, element in enumerate(citibank_patterns, 1):
                    print(f"  Element {i}:")
                    print(f"    Pattern: {element['pattern']}")
                    print(f"    Tag: {element['element']}")
                    print(f"    ID: {element['id']}")
                    print(f"    Class: {element['className']}")
                    print(f"    Input Count: {element['inputCount']}")
                    print(f"    Input Types: {element['inputTypes']}")
                    print(f"    Text: {element['textContent']}")
                    print()
                
                # Step 7: Check page source for form-related content
                print("\n📋 STEP 7: PAGE SOURCE ANALYSIS")
                print("-" * 40)
                
                page_content = await page.content()
                
                # Look for form-related keywords in page source
                form_keywords = [
                    'form',
                    'input',
                    'submit',
                    'button',
                    'apply',
                    'application',
                    'registration',
                    'enquiry',
                    'contact',
                    'request',
                    'booking',
                    'appointment',
                    'citigold',
                    'private client',
                    'welcome',
                    'reward',
                    'bonus',
                    'gift',
                    'benefit',
                    'privilege',
                    'exclusive',
                    'premium',
                    'vip',
                    'wealth',
                    'investment',
                    'account',
                    'service',
                    'product',
                    'offer',
                    'promotion'
                ]
                
                print("Form-related keywords found in page source:")
                for keyword in form_keywords:
                    count = page_content.lower().count(keyword.lower())
                    if count > 0:
                        print(f"  '{keyword}': {count} occurrences")
                
                # Look for specific form patterns in HTML
                form_patterns = [
                    '<form',
                    '<input',
                    '<button',
                    '<select',
                    '<textarea',
                    'type="submit"',
                    'type="button"',
                    'onclick=',
                    'onsubmit=',
                    'action=',
                    'method=',
                    'name=',
                    'id=',
                    'class=',
                    'data-',
                    'citigold',
                    'private',
                    'client',
                    'apply',
                    'application',
                    'registration',
                    'enquiry',
                    'contact',
                    'request',
                    'booking',
                    'appointment',
                    'welcome',
                    'reward',
                    'bonus',
                    'gift',
                    'benefit',
                    'privilege',
                    'exclusive',
                    'premium',
                    'vip',
                    'wealth',
                    'investment',
                    'account',
                    'service',
                    'product',
                    'offer',
                    'promotion'
                ]
                
                print("\nForm-related patterns found in HTML:")
                for pattern in form_patterns:
                    count = page_content.lower().count(pattern.lower())
                    if count > 0:
                        print(f"  '{pattern}': {count} occurrences")
                
                print("\n" + "=" * 60)
                print("🔍 DEBUGGING COMPLETE")
                print("=" * 60)
                
            except Exception as e:
                print(f"❌ Error during debugging: {e}")
                logger.error(f"Debug error: {e}")
            
            finally:
                await browser.close()
    
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(debug_citibank_form_detection())
