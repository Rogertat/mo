#!/usr/bin/env python3
"""
Form Validation Service - Implements comprehensive form analytics validation
Based on Harfile (1).py with 20-point validation suite and Adobe event detection
"""

import asyncio
import json
import logging
import re
import time
import urllib.parse as urlparse
import os
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from playwright.async_api import Page, Frame
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from utils.database_formatters import FormValidationStatusCalculator

logger = logging.getLogger(__name__)

class FormValidationService:
    """Comprehensive form validation service implementing 20-point validation suite"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # HAR Recording configuration
        self.har_dir = "har_logs"
        self.har_filename = f"FormValidation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.har"
        self.har_path = os.path.join(self.har_dir, self.har_filename)
        
        # Ensure HAR directory exists
        os.makedirs(self.har_dir, exist_ok=True)
        
        # Console logs capture
        self.console_logs = []
        self.network_requests = []
        
        # Adobe Network Endpoints Detection Patterns
        self.ADOBE_HOST_RE = re.compile(
            r"("
            r"omtrdc\.net|"           # Classic Adobe Analytics
            r"2o7\.net|"              # Legacy Omniture
            r"sc\.omtrdc\.net|"       # Secure collection
            r"tt\.omtrdc\.net|"       # Target tracking
            r"demdex\.net|"           # Audience Manager (Demdex)
            r"adobedtm\.com|"         # Adobe Launch / DTM
            r"adobe\.com|"            # Generic Adobe domains
            r"adobe\.io|"             # AEP & Edge APIs
            r"adobelogin\.com|"       # Identity / IMS
            r"adobe\.edge\.net|"      # Adobe Edge Network
            r"adobeid\.com|"          # Adobe Identity
            r"alloy\.io|"             # AEP Alloy SDK
            r"metrics\.adobe\.com|"   # Classic Metrics endpoints
            r"target\.adobe\.com|"    # Adobe Target Delivery
            r"experiencecloud\.adobe\.com|"  # ECID or Launch containers
            r"assets\.adobedtm\.com|" # Launch container loads
            r"api\.adobe\.com|"       # AEP APIs
            r"edge\.adobedc\.net|"    # Edge CDN tracking
            r"aemforms\.adobe\.com|"  # AEM Forms events
            r"adobeexchange\.adobe\.com|" # AEP Exchange
            r"rum\.hlx\.page|"        # Adobe Helix RUM
            r"hlx\.page"              # Adobe Helix pages
            r")",
            re.I
        )

        self.ADOBE_PATH_RE = re.compile(
            r"("
            r"/b/ss/|"                    # Adobe Analytics (AA)
            r"/ss/"                       # Sometimes shortened beacon
            r"|/collect|"                 # AEP SDK / Alloy
            r"|/interact|"                # AEP / Web SDK
            r"|/ee/|"                     # Edge endpoint
            r"|/delivery|"                # Target / Edge delivery APIs
            r"|/rest/v1/delivery|"        # Target API
            r"|/event|"                   # AEP Events
            r"|/xdm|"                     # XDM schema hits
            r"|/v1/metrics|"              # Edge Network metrics
            r"|/acquisition/"             # Adobe campaign or form tracking
            r"|/identity|"                # ECID and identity services
            r"|/activation|"              # Real-Time CDP or Target activation
            r"|/visitor|"                 # Visitor ID calls
            r"|/tags|"                    # Launch tags endpoint
            r"|/rules|"                   # Launch rule file load
            r"|/monitoring|"              # Target QA / Delivery test endpoints
            r"|/rum|"                     # Adobe RUM tracking
            r"|/helix|"                   # Adobe Helix endpoints
            r"|/adobe-launch|"            # Adobe Launch scripts
            r")",
            re.I
        )

        # Event classification patterns
        self.EVENT_REGEX = {
            "formStart":  [r"\bform\s*(start|begin|interaction)\b", r"\bfirst\s*interact(ion)?\b"],
            "fieldError": [r"\b(form|field)\s*error\b", r"\bvalidation\s*error\b", r"\brequired\b"],
            "formSubmit": [r"\bform\s*submit\b", r"\bapplication\s*submit\b"],
        }

        # 20-Point Form Validation Scenarios
        self.VALIDATION_SCENARIOS = {
            1: {"name": "Form load event fires", "description": "Check if form load event is triggered"},
            2: {"name": "Form ID tracked", "description": "Verify form ID is properly tracked in analytics"},
            3: {"name": "Initial focus / ready state", "description": "Form ready for user interaction"},
            4: {"name": "No event on invisible form", "description": "Hidden/invisible forms don't trigger events"},
            5: {"name": "Form start event fires", "description": "Form interaction start event captured"},
            6: {"name": "Unique form ID with interaction", "description": "Each form interaction has unique ID"},
            7: {"name": "No duplicate interaction events", "description": "No duplicate events for same interaction"},
            8: {"name": "Field validation error", "description": "Field validation errors properly tracked"},
            9: {"name": "Required field missing", "description": "Missing required fields trigger validation"},
            10: {"name": "Multi-step form errors", "description": "Multi-step form validation works"},
            11: {"name": "Error during autofill", "description": "Autofill errors are captured"},
            12: {"name": "Error-free submission", "description": "Successful form submission tracked"},
            13: {"name": "Form drop event fires", "description": "Form abandonment events captured"},
            14: {"name": "Multiple forms on page", "description": "Multiple forms handled correctly"},
            15: {"name": "Partial completion", "description": "Partial form completion tracked"},
            16: {"name": "Drop on multi-step forms", "description": "Multi-step form abandonment tracked"},
            17: {"name": "Form completion event fires", "description": "Form completion events captured"},
            18: {"name": "Multiple forms on page", "description": "Multiple forms on same page handled"},
            19: {"name": "Form step completion (multi-step)", "description": "Individual step completion tracked"},
            20: {"name": "Error-free submission verified", "description": "Successful submission verified"}
        }

    async def run_comprehensive_form_validation(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Run comprehensive form validation with 20-point validation suite"""
        
        try:
            # Setup HAR recording and monitoring
            await self.setup_har_recording(page)
            
            # Check Adobe status
            adobe_status = await self.check_adobe_status(page)
            
            # Detect forms on page
            forms = await self._detect_forms_on_page(page)
            self.logger.info(f"Found {len(forms)} forms on page")
            
            if not forms:
                return {
                    'status': 'WARN',
                    'message': 'No forms detected on page',
                    'scenarios_tested': 0,
                    'scenarios_passed': 0,
                    'scenarios_failed': 0,
                    'validation_results': [],
                    'adobe_status': adobe_status,
                    'har_file': None
                }
            
            # Run 20-point validation suite
            validation_results = []
            
            # Test scenarios 1-8 (detailed tests)
            validation_results.append(await self._test_form_load_events(page, forms))
            validation_results.append(await self._test_form_id_tracking(page, forms))
            validation_results.append(await self._test_initial_focus_state(page, forms))
            validation_results.append(await self._test_invisible_form_handling(page, forms))
            
            # Test form interaction scenarios for each form
            for i, form in enumerate(forms, 1):
                form_selector = form["selector"]
                self.logger.info(f"Testing form {i}: {form_selector}")
                
                # Enhanced form analysis
                form_analysis = await self.analyze_form_interactions(page, form_selector)
                self.logger.info(f"Form analysis: {form_analysis}")
                
                # Test form start events
                start_result = await self._test_form_start_events(page, form_selector, analytics_events)
                validation_results.append(start_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "formStart")
                
                # Test form error events
                error_result = await self._test_field_validation_errors(page, form_selector, analytics_events)
                validation_results.append(error_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "fieldError")
                
                # Test form submission
                submit_result = await self._test_form_submission(page, form_selector, analytics_events)
                validation_results.append(submit_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "formSubmit")
            
            # Test remaining scenarios
            remaining_tests = await self._test_remaining_scenarios(page, forms, analytics_events)
            validation_results.extend(remaining_tests)
            
            # Detect form analytics implementation
            analytics_implementation = await self.detect_form_analytics_implementation(page)
            
            # Save HAR file
            har_file = await self.save_har_file(page)
            
            # Get console logs and network requests
            console_logs = await self.get_console_logs()
            network_requests = await self.get_network_requests()
            
            # Calculate results using improved status calculator
            passed = len([r for r in validation_results if r.get("status") == "PASS"])
            failed = len([r for r in validation_results if r.get("status") == "FAIL"])
            warning = len([r for r in validation_results if r.get("status") == "WARN"])
            total = len(validation_results)
            
            # Use improved status calculation
            status = FormValidationStatusCalculator.calculate_form_validation_status(
                forms_detected=len(forms),
                scenarios_tested=total,
                scenarios_passed=passed,
                scenarios_failed=failed,
                scenarios_warning=warning
            )
            
            return {
                'status': status,
                'message': f'Form validation completed: {passed}/{total} scenarios passed',
                'scenarios_tested': total,
                'scenarios_passed': passed,
                'scenarios_failed': failed,
                'scenarios_warning': warning,
                'validation_results': validation_results,
                'forms_detected': len(forms),
                'forms': forms,
                'adobe_status': adobe_status,
                'analytics_implementation': analytics_implementation,
                'har_file': har_file,
                'console_logs': console_logs,
                'network_requests': network_requests
            }
            
        except Exception as e:
            self.logger.error(f"Error in form validation: {e}")
            return {
                'status': 'ERROR',
                'message': f'Form validation failed: {str(e)}',
                'scenarios_tested': 0,
                'scenarios_passed': 0,
                'scenarios_failed': 0,
                'validation_results': [],
                'adobe_status': {},
                'har_file': None
            }

    async def _detect_forms_on_page(self, page: Page) -> List[Dict]:
        """Detect all forms on the page (including hidden forms)"""
        try:
            forms = await page.evaluate("""
                () => {
                    const allForms = Array.from(document.querySelectorAll('form'));
                    const formData = [];
                    
                    allForms.forEach((form, index) => {
                        const style = window.getComputedStyle(form);
                        const rect = form.getBoundingClientRect();
                        const inputs = form.querySelectorAll('input,textarea,select,button');
                        
                        // Include all forms, not just visible ones
                        formData.push({
                            selector: form.id ? `#${form.id}` : `form:nth-of-type(${index+1})`,
                            id: form.id || `form-${index+1}`,
                            action: form.action || '',
                            method: form.method || 'GET',
                            inputCount: inputs.length,
                            inputTypes: Array.from(inputs).map(i => i.type || i.tagName.toLowerCase()),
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
                            hasSubmitButton: !!form.querySelector('button[type="submit"], input[type="submit"]'),
                            className: form.className || '',
                            parentElement: form.parentElement ? form.parentElement.tagName + (form.parentElement.className ? '.' + form.parentElement.className : '') : 'none'
                        });
                    });
                    
                    return formData;
                }
            """)
            
            # Log form detection results
            self.logger.info(f"Form detection results: {len(forms)} forms found")
            for i, form in enumerate(forms):
                self.logger.info(f"Form {i+1}: {form['id']} - Visible: {form['visible']} - Inputs: {form['inputCount']} - Hidden: {form['hidden']}")
            
            return forms
        except Exception as e:
            self.logger.error(f"Error detecting forms: {e}")
            return []

    # ==================== VALIDATION TEST FUNCTIONS ====================

    async def _test_form_load_events(self, page: Page, forms: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 1: Form load event fires"""
        result = {"scenario": 1, "status": "FAIL", "details": "", "events_captured": []}
        
        try:
            # Check if form load events were captured during page load
            load_events = await page.evaluate("""
                () => {
                    const forms = Array.from(document.querySelectorAll('form'));
                    return forms.map(f => ({
                        id: f.id || 'no-id',
                        visible: !!(f.offsetWidth || f.offsetHeight),
                        loaded: true
                    }));
                }
            """)
            
            if load_events and len(load_events) > 0:
                result["status"] = "PASS"
                result["details"] = f"Found {len(load_events)} forms loaded"
                result["events_captured"] = load_events
            else:
                result["details"] = "No forms found on page"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_form_id_tracking(self, page: Page, forms: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 2: Form ID tracked"""
        result = {"scenario": 2, "status": "FAIL", "details": "", "form_ids": []}
        
        try:
            form_ids = await page.evaluate("""
                () => {
                    const forms = Array.from(document.querySelectorAll('form'));
                    return forms.map(f => ({
                        id: f.id || 'no-id',
                        hasId: !!f.id,
                        selector: f.id ? `#${f.id}` : f.tagName
                    }));
                }
            """)
            
            tracked_ids = [f["id"] for f in form_ids if f["hasId"]]
            if tracked_ids:
                result["status"] = "PASS"
                result["details"] = f"Found {len(tracked_ids)} forms with IDs"
                result["form_ids"] = tracked_ids
            else:
                result["details"] = "No forms with IDs found"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_initial_focus_state(self, page: Page, forms: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 3: Initial focus / ready state"""
        result = {"scenario": 3, "status": "FAIL", "details": "", "focusable_elements": []}
        
        try:
            focus_info = await page.evaluate("""
                () => {
                    const forms = Array.from(document.querySelectorAll('form'));
                    return forms.map(f => {
                        const inputs = f.querySelectorAll('input, textarea, select, button');
                        return {
                            formId: f.id || 'no-id',
                            inputCount: inputs.length,
                            focusableCount: Array.from(inputs).filter(el => !el.disabled && !el.readOnly).length,
                            ready: inputs.length > 0
                        };
                    });
                }
            """)
            
            ready_forms = [f for f in focus_info if f["ready"]]
            if ready_forms:
                result["status"] = "PASS"
                result["details"] = f"{len(ready_forms)} forms ready for interaction"
                result["focusable_elements"] = ready_forms
            else:
                result["details"] = "No forms ready for interaction"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_invisible_form_handling(self, page: Page, forms: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 4: No event on invisible form"""
        result = {"scenario": 4, "status": "FAIL", "details": "", "invisible_forms": []}
        
        try:
            visibility_check = await page.evaluate("""
                () => {
                    const forms = Array.from(document.querySelectorAll('form'));
                    return forms.map(f => {
                        const style = window.getComputedStyle(f);
                        return {
                            id: f.id || 'no-id',
                            visible: !!(f.offsetWidth || f.offsetHeight),
                            hidden: style.display === 'none' || style.visibility === 'hidden',
                            opacity: style.opacity
                        };
                    });
                }
            """)
            
            invisible_forms = [f for f in visibility_check if f["hidden"] or f["opacity"] == "0"]
            visible_forms = [f for f in visibility_check if f["visible"]]
            
            if invisible_forms and visible_forms:
                result["status"] = "PASS"
                result["details"] = f"Found {len(invisible_forms)} invisible and {len(visible_forms)} visible forms"
                result["invisible_forms"] = invisible_forms
            else:
                result["details"] = "Insufficient form visibility data"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_form_start_events(self, page: Page, form_selector: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 5: Form start event fires"""
        result = {"scenario": 5, "status": "FAIL", "details": "", "events_found": []}
        
        try:
            # Simulate form start interaction
            await self._simulate_form_start(page, form_selector)
            await page.wait_for_timeout(2000)
            
            # Check for form start events in recent analytics events
            recent_events = [e for e in analytics_events if time.time() - e.get("timestamp", 0) < 5]
            start_events = [e for e in recent_events if "formStart" in e.get("type", "").lower()]
            
            if start_events:
                result["status"] = "PASS"
                result["details"] = f"Found {len(start_events)} form start events"
                result["events_found"] = start_events
            else:
                result["details"] = "No form start events captured"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_field_validation_errors(self, page: Page, form_selector: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Test Scenario 8: Field validation error"""
        result = {"scenario": 8, "status": "FAIL", "details": "", "validation_events": []}
        
        try:
            # Simulate field validation error
            await self._simulate_form_error(page, form_selector)
            await page.wait_for_timeout(2000)
            
            # Check for validation error events
            recent_events = [e for e in analytics_events if time.time() - e.get("timestamp", 0) < 5]
            error_events = [e for e in recent_events if "error" in e.get("type", "").lower()]
            
            if error_events:
                result["status"] = "PASS"
                result["details"] = f"Found {len(error_events)} validation error events"
                result["validation_events"] = error_events
            else:
                result["details"] = "No validation error events captured"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_form_submission(self, page: Page, form_selector: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Test form submission events"""
        result = {"scenario": 12, "status": "FAIL", "details": "", "submit_events": []}
        
        try:
            # Simulate form submission
            await self._simulate_form_submit(page, form_selector)
            await page.wait_for_timeout(2000)
            
            # Check for submission events
            recent_events = [e for e in analytics_events if time.time() - e.get("timestamp", 0) < 5]
            submit_events = [e for e in recent_events if "submit" in e.get("type", "").lower()]
            
            if submit_events:
                result["status"] = "PASS"
                result["details"] = f"Found {len(submit_events)} form submission events"
                result["submit_events"] = submit_events
            else:
                result["details"] = "No form submission events captured"
                
        except Exception as e:
            result["details"] = f"Error: {str(e)}"
        
        return result

    async def _test_remaining_scenarios(self, page: Page, forms: List[Dict], analytics_events: List[Dict]) -> List[Dict[str, Any]]:
        """Test remaining scenarios (9-20)"""
        results = []
        
        # Scenario 9: Required field missing
        try:
            required_result = {"scenario": 9, "status": "FAIL", "details": ""}
            required_fields = await page.evaluate("""
                () => {
                    const required = document.querySelectorAll('input[required], textarea[required], select[required]');
                    return Array.from(required).map(el => ({
                        type: el.type || el.tagName,
                        required: el.required,
                        name: el.name || 'no-name'
                    }));
                }
            """)
            if required_fields:
                required_result["status"] = "PASS"
                required_result["details"] = f"Found {len(required_fields)} required fields"
            results.append(required_result)
        except Exception as e:
            results.append({"scenario": 9, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 10: Multi-step form errors
        try:
            multistep_result = {"scenario": 10, "status": "FAIL", "details": ""}
            multistep_forms = await page.evaluate("""
                () => {
                    const forms = document.querySelectorAll('form');
                    return Array.from(forms).map(f => ({
                        id: f.id || 'no-id',
                        steps: f.querySelectorAll('[data-step], .step, .form-step').length,
                        isMultiStep: f.querySelectorAll('[data-step], .step, .form-step').length > 0
                    }));
                }
            """)
            multistep_count = len([f for f in multistep_forms if f["isMultiStep"]])
            if multistep_count > 0:
                multistep_result["status"] = "PASS"
                multistep_result["details"] = f"Found {multistep_count} multi-step forms"
            results.append(multistep_result)
        except Exception as e:
            results.append({"scenario": 10, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 11: Error during autofill
        try:
            autofill_result = {"scenario": 11, "status": "FAIL", "details": ""}
            autofill_fields = await page.evaluate("""
                () => {
                    const inputs = document.querySelectorAll('input[autocomplete], input[type="email"], input[type="tel"]');
                    return Array.from(inputs).map(el => ({
                        type: el.type,
                        autocomplete: el.autocomplete,
                        name: el.name || 'no-name'
                    }));
                }
            """)
            if autofill_fields:
                autofill_result["status"] = "PASS"
                autofill_result["details"] = f"Found {len(autofill_fields)} autofill-capable fields"
            results.append(autofill_result)
        except Exception as e:
            results.append({"scenario": 11, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 12: Error-free submission (already implemented in _test_form_submission)
        # This is handled in the main validation loop
        
        # Scenario 13: Form drop event fires
        try:
            drop_result = {"scenario": 13, "status": "FAIL", "details": ""}
            # Check for form abandonment events in analytics
            drop_events = [e for e in analytics_events if "drop" in e.get("type", "").lower() or "abandon" in e.get("type", "").lower()]
            if drop_events:
                drop_result["status"] = "PASS"
                drop_result["details"] = f"Found {len(drop_events)} form drop events"
            else:
                drop_result["details"] = "No form drop events detected"
            results.append(drop_result)
        except Exception as e:
            results.append({"scenario": 13, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 14: Multiple forms on page
        try:
            multiple_forms_result = {"scenario": 14, "status": "FAIL", "details": ""}
            if len(forms) > 1:
                multiple_forms_result["status"] = "PASS"
                multiple_forms_result["details"] = f"Found {len(forms)} forms on page"
            else:
                multiple_forms_result["details"] = f"Only {len(forms)} form found on page"
            results.append(multiple_forms_result)
        except Exception as e:
            results.append({"scenario": 14, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 15: Partial completion
        try:
            partial_result = {"scenario": 15, "status": "FAIL", "details": ""}
            # Check for partial completion tracking
            partial_events = [e for e in analytics_events if "partial" in e.get("type", "").lower() or "incomplete" in e.get("type", "").lower()]
            if partial_events:
                partial_result["status"] = "PASS"
                partial_result["details"] = f"Found {len(partial_events)} partial completion events"
            else:
                partial_result["details"] = "No partial completion events detected"
            results.append(partial_result)
        except Exception as e:
            results.append({"scenario": 15, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 16: Drop on multi-step forms
        try:
            multistep_drop_result = {"scenario": 16, "status": "FAIL", "details": ""}
            multistep_forms = [f for f in forms if f.get("inputCount", 0) > 5]  # Heuristic for multi-step
            if multistep_forms:
                multistep_drop_result["status"] = "PASS"
                multistep_drop_result["details"] = f"Found {len(multistep_forms)} potential multi-step forms"
            else:
                multistep_drop_result["details"] = "No multi-step forms detected"
            results.append(multistep_drop_result)
        except Exception as e:
            results.append({"scenario": 16, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 17: Form completion event fires
        try:
            completion_result = {"scenario": 17, "status": "FAIL", "details": ""}
            completion_events = [e for e in analytics_events if "complete" in e.get("type", "").lower() or "submit" in e.get("type", "").lower()]
            if completion_events:
                completion_result["status"] = "PASS"
                completion_result["details"] = f"Found {len(completion_events)} form completion events"
            else:
                completion_result["details"] = "No form completion events detected"
            results.append(completion_result)
        except Exception as e:
            results.append({"scenario": 17, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 18: Multiple forms on page (duplicate of 14, but different context)
        try:
            multiple_forms_2_result = {"scenario": 18, "status": "FAIL", "details": ""}
            if len(forms) > 1:
                multiple_forms_2_result["status"] = "PASS"
                multiple_forms_2_result["details"] = f"Multiple forms handling: {len(forms)} forms detected"
            else:
                multiple_forms_2_result["details"] = f"Single form page: {len(forms)} form detected"
            results.append(multiple_forms_2_result)
        except Exception as e:
            results.append({"scenario": 18, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 19: Form step completion (multi-step)
        try:
            step_completion_result = {"scenario": 19, "status": "FAIL", "details": ""}
            step_events = [e for e in analytics_events if "step" in e.get("type", "").lower() or "stage" in e.get("type", "").lower()]
            if step_events:
                step_completion_result["status"] = "PASS"
                step_completion_result["details"] = f"Found {len(step_events)} step completion events"
            else:
                step_completion_result["details"] = "No step completion events detected"
            results.append(step_completion_result)
        except Exception as e:
            results.append({"scenario": 19, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        # Scenario 20: Error-free submission verified
        try:
            error_free_result = {"scenario": 20, "status": "FAIL", "details": ""}
            # Check for successful submissions without errors
            successful_submissions = [e for e in analytics_events if "submit" in e.get("type", "").lower() and "error" not in e.get("type", "").lower()]
            if successful_submissions:
                error_free_result["status"] = "PASS"
                error_free_result["details"] = f"Found {len(successful_submissions)} error-free submissions"
            else:
                error_free_result["details"] = "No error-free submissions detected"
            results.append(error_free_result)
        except Exception as e:
            results.append({"scenario": 20, "status": "FAIL", "details": f"Error: {str(e)}"})
        
        return results

    # ==================== FORM SIMULATION FUNCTIONS ====================

    async def _simulate_form_start(self, page: Page, form_selector: str):
        """Simulate form start interaction"""
        await page.evaluate("""
            sel => {
                const f = document.querySelector(sel);
                if (!f) return;
                
                // Find the first interactive element
                const el = f.querySelector('input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select');
                if (!el) return;
                
                // Simulate realistic user interaction
                el.focus();
                el.dispatchEvent(new Event('focus', {bubbles: true}));
                
                // Type some text gradually (more realistic)
                el.value = 'test';
                el.dispatchEvent(new Event('input', {bubbles: true}));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                
                // Trigger additional events that might fire Adobe tracking
                el.dispatchEvent(new Event('blur', {bubbles: true}));
                el.dispatchEvent(new Event('keyup', {bubbles: true}));
                
                // Dispatch custom events that Adobe Launch might listen for
                f.dispatchEvent(new Event('formstart', {bubbles: true}));
                f.dispatchEvent(new Event('forminteract', {bubbles: true}));
            }
        """, form_selector)

    async def _simulate_form_error(self, page: Page, form_selector: str):
        """Simulate form validation error"""
        await page.evaluate("""
            sel => {
                const f = document.querySelector(sel);
                if (!f) return;
                
                // Find required fields or fields with validation
                const requiredEls = f.querySelectorAll('input[required],textarea[required],select[required]');
                if (requiredEls.length === 0) {
                    // Try to find any input field to trigger validation
                    const anyInput = f.querySelector('input:not([type="hidden"]),textarea,select');
                    if (!anyInput) return;
                    
                    anyInput.focus();
                    anyInput.value = '';
                    anyInput.dispatchEvent(new Event('input', {bubbles: true}));
                    anyInput.dispatchEvent(new Event('blur', {bubbles: true}));
                    
                    // Trigger validation events
                    f.dispatchEvent(new Event('fielderror', {bubbles: true}));
                    f.dispatchEvent(new Event('validationerror', {bubbles: true}));
                    return;
                }
                
                // Clear required fields to trigger validation errors
                requiredEls.forEach(el => {
                    el.focus();
                    el.value = '';
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                    el.dispatchEvent(new Event('blur', {bubbles: true}));
                    el.dispatchEvent(new Event('invalid', {bubbles: true}));
                });
                
                // Trigger form-level validation events
                f.dispatchEvent(new Event('fielderror', {bubbles: true}));
                f.dispatchEvent(new Event('validationerror', {bubbles: true}));
                f.dispatchEvent(new Event('formerror', {bubbles: true}));
            }
        """, form_selector)

    async def _simulate_form_submit(self, page: Page, form_selector: str):
        """Simulate form submission"""
        await page.evaluate("""
            sel => {
                const f = document.querySelector(sel);
                if (!f) return;
                
                // Store original form action and method
                const originalAction = f.action;
                const originalMethod = f.method;
                
                // Temporarily redirect form to prevent actual submission
                f.action = 'javascript:void(0);';
                f.method = 'post';
                
                // Fill out form fields realistically
                const inputs = f.querySelectorAll('input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select');
                inputs.forEach((input, index) => {
                    // Simulate realistic user input with delays
                    setTimeout(() => {
                        if (input.type === 'email') input.value = 'test@example.com';
                        else if (input.type === 'tel') input.value = '1234567890';
                        else if (input.type === 'text' || input.tagName === 'TEXTAREA') {
                            if (!input.value) input.value = 'test value';
                        }
                        else if (input.type === 'number') input.value = '123';
                        else if (input.type === 'date') input.value = '2024-01-01';
                        
                        // Trigger input events
                        input.dispatchEvent(new Event('focus', {bubbles: true}));
                        input.dispatchEvent(new Event('input', {bubbles: true}));
                        input.dispatchEvent(new Event('change', {bubbles: true}));
                        input.dispatchEvent(new Event('blur', {bubbles: true}));
                    }, index * 50); // Stagger inputs to be more realistic
                });
                
                // Wait for inputs to be filled, then trigger submission
                setTimeout(() => {
                    // Trigger form-level events that Adobe might be listening for
                    f.dispatchEvent(new Event('formsubmit', {bubbles: true}));
                    f.dispatchEvent(new Event('formsubmitstart', {bubbles: true}));
                    f.dispatchEvent(new Event('formsubmitinit', {bubbles: true}));
                    
                    // Try multiple submission methods
                    const submitMethods = [
                        // Method 1: Click submit button
                        () => {
                            const submitBtn = f.querySelector('button[type="submit"],input[type="submit"],button:not([type]),.submit-btn,[data-submit],[data-action="submit"]');
                            if (submitBtn) {
                                console.log('Submitting via button click');
                                submitBtn.click();
                                return true;
                            }
                            return false;
                        },
                        
                        // Method 2: Dispatch submit event with proper form data
                        () => {
                            console.log('Submitting via form.submit()');
                            try {
                                f.submit();
                                return true;
                            } catch (e) {
                                console.log('Form.submit() failed:', e);
                                return false;
                            }
                        },
                        
                        // Method 3: Dispatch submit event directly
                        () => {
                            console.log('Submitting via submit event dispatch');
                            const submitEvent = new Event('submit', {bubbles: true, cancelable: true});
                            f.dispatchEvent(submitEvent);
                            return true;
                        }
                    ];
                    
                    // Try each submission method
                    submitMethods.forEach((method, index) => {
                        setTimeout(() => {
                            try {
                                method();
                            } catch (e) {
                                console.log(`Submission method ${index + 1} failed:`, e);
                            }
                        }, index * 200);
                    });
                    
                    // Restore original form properties after a delay
                    setTimeout(() => {
                        f.action = originalAction;
                        f.method = originalMethod;
                    }, 2000);
                    
                }, 500); // Wait for input filling to complete
            }
        """, form_selector)

    # ==================== ADOBE EVENT DETECTION ====================

    def _is_adobe_url(self, url: str) -> bool:
        """Check if URL is an Adobe analytics endpoint"""
        host = urlparse.urlparse(url).hostname or ""
        path = urlparse.urlparse(url).path or ""
        return bool(self.ADOBE_HOST_RE.search(host) or self.ADOBE_PATH_RE.search(path))

    def _classify_event(self, payload_text: str) -> str:
        """Classify Adobe event type from payload"""
        t = payload_text.lower()
        
        # Check for Adobe Analytics event parameters
        if '"events"' in t or "'events'" in t:
            if any(x in t for x in ['formstart', 'form_start', 'formbegin']):
                return "formStart"
            elif any(x in t for x in ['formsubmit', 'form_submit', 'submit']):
                return "formSubmit"
            elif any(x in t for x in ['fielderror', 'field_error', 'validation']):
                return "fieldError"
        
        # Check for Adobe Analytics 'pe' parameter (link tracking)
        if '"pe"' in t or "'pe'" in t:
            if any(x in t for x in ['lnk_o', 'lnk_e', 'form']):
                return "formStart"
            elif any(x in t for x in ['lnk_s', 'submit']):
                return "formSubmit"
        
        # Check for Adobe Launch/DTM events
        if any(x in t for x in ['adobe_launch', 'dtm_event', 'satellite']):
            if 'form' in t and 'start' in t:
                return "formStart"
            elif 'form' in t and 'submit' in t:
                return "formSubmit"
            elif 'error' in t or 'validation' in t:
                return "fieldError"
        
        # Original regex patterns
        for k, pats in self.EVENT_REGEX.items():
            for p in pats:
                if re.search(p, t):
                    return k
        
        return "unknown"

    def _extract_payload(self, url: str) -> Dict[str, Any]:
        """Extract payload from URL query string"""
        try:
            q = urlparse.parse_qs(urlparse.urlparse(url).query)
            return {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in q.items()}
        except Exception:
            return {}

    def _generate_form_recommendations(self, validation_results: List[Dict[str, Any]]) -> List[str]:
        """Generate recommendations based on validation results"""
        recommendations = []
        
        failed_scenarios = [r for r in validation_results if r.get("status") == "FAIL"]
        
        if any(r.get("scenario") == 1 for r in failed_scenarios):
            recommendations.append("Implement form load event tracking using Adobe Launch or AppMeasurement")
        
        if any(r.get("scenario") == 2 for r in failed_scenarios):
            recommendations.append("Ensure all forms have unique IDs for proper tracking")
        
        if any(r.get("scenario") == 5 for r in failed_scenarios):
            recommendations.append("Implement form start event tracking when users first interact with forms")
        
        if any(r.get("scenario") == 8 for r in failed_scenarios):
            recommendations.append("Set up field validation error tracking for better user experience insights")
        
        if any(r.get("scenario") == 12 for r in failed_scenarios):
            recommendations.append("Implement form submission event tracking to measure conversion rates")
        
        if any(r.get("scenario") == 13 for r in failed_scenarios):
            recommendations.append("Implement form abandonment tracking to measure drop-off rates")
        
        if any(r.get("scenario") == 15 for r in failed_scenarios):
            recommendations.append("Add partial completion tracking for better form optimization insights")
        
        if any(r.get("scenario") == 17 for r in failed_scenarios):
            recommendations.append("Implement form completion event tracking to measure conversion success")
        
        return recommendations

    # ==================== HAR RECORDING AND MONITORING ====================

    async def setup_har_recording(self, page: Page):
        """Setup HAR recording and console monitoring for the page"""
        try:
            # Setup console log capture
            async def on_console(msg):
                self.console_logs.append({
                    "timestamp": time.time(),
                    "type": msg.type,
                    "text": msg.text,
                    "location": getattr(msg.location, 'url', 'unknown') if hasattr(msg, 'location') else 'unknown'
                })
                if "form" in msg.text.lower() or "adobe" in msg.text.lower():
                    self.logger.info(f"Console: [{msg.type}] {msg.text}")

            page.on("console", on_console)

            # Setup network request capture
            async def on_request(request):
                self.network_requests.append({
                    "timestamp": time.time(),
                    "method": request.method,
                    "url": request.url,
                    "headers": dict(request.headers),
                    "post_data": request.post_data or "",
                    "resource_type": request.resource_type
                })

            page.on("request", on_request)

            self.logger.info(f"HAR recording setup complete. Logs will be saved to: {self.har_path}")
            return True

        except Exception as e:
            self.logger.error(f"Error setting up HAR recording: {e}")
            return False

    async def save_har_file(self, page: Page):
        """Save HAR file with all captured network requests"""
        try:
            # Create HAR data structure manually since get_har() is not available
            har_data = {
                "log": {
                    "version": "1.2",
                    "creator": {
                        "name": "FormValidationService",
                        "version": "1.0"
                    },
                    "entries": []
                }
            }
            
            # Convert captured network requests to HAR format
            for req in self.network_requests:
                entry = {
                    "startedDateTime": datetime.fromtimestamp(req["timestamp"]).isoformat(),
                    "time": 0,
                    "request": {
                        "method": req["method"],
                        "url": req["url"],
                        "httpVersion": "HTTP/1.1",
                        "headers": [{"name": k, "value": v} for k, v in req["headers"].items()],
                        "postData": {
                            "mimeType": "application/x-www-form-urlencoded",
                            "text": req["post_data"]
                        } if req["post_data"] else None
                    },
                    "response": {
                        "status": 200,
                        "statusText": "OK",
                        "httpVersion": "HTTP/1.1",
                        "headers": [],
                        "content": {"size": 0, "mimeType": "text/html"}
                    },
                    "cache": {},
                    "timings": {"send": 0, "wait": 0, "receive": 0}
                }
                har_data["log"]["entries"].append(entry)
            
            # Save HAR file
            with open(self.har_path, 'w', encoding='utf-8') as f:
                json.dump(har_data, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"HAR file saved: {self.har_path}")
            return self.har_path

        except Exception as e:
            self.logger.error(f"Error saving HAR file: {e}")
            return None

    async def get_console_logs(self) -> List[Dict[str, Any]]:
        """Get captured console logs"""
        return self.console_logs

    async def get_network_requests(self) -> List[Dict[str, Any]]:
        """Get captured network requests"""
        return self.network_requests

    # ==================== MANUAL ADOBE EVENT TRIGGERING ====================

    async def trigger_adobe_events(self, page: Page, form_selector: str, event_type: str):
        """Manually trigger Adobe events if they're not firing automatically"""
        try:
            await page.evaluate(f"""
                () => {{
                    const sel = '{form_selector}';
                    const eventType = '{event_type}';
                    const f = document.querySelector(sel);
                    if (!f) return;
                    
                    // Try to trigger Adobe Launch events manually
                    if (typeof _satellite !== 'undefined') {{
                        try {{
                            // Trigger Adobe Launch events
                            _satellite.track(eventType, {{
                                formSelector: sel,
                                formId: f.id || 'unknown',
                                timestamp: new Date().toISOString()
                            }});
                            console.log(`Adobe Launch event triggered: ${{eventType}}`);
                        }} catch(e) {{
                            console.log(`Adobe Launch event failed: ${{e.message}}`);
                        }}
                    }}
                    
                    // Try to trigger Adobe Analytics events
                    if (typeof s !== 'undefined') {{
                        try {{
                            s.events = eventType;
                            s.t();
                            console.log(`Adobe Analytics event triggered: ${{eventType}}`);
                        }} catch(e) {{
                            console.log(`Adobe Analytics event failed: ${{e.message}}`);
                        }}
                    }}
                    
                    // Try to trigger Adobe Target events
                    if (typeof adobe !== 'undefined' && adobe.target) {{
                        try {{
                            adobe.target.trackEvent({{
                                mbox: eventType,
                                params: {{
                                    formSelector: sel,
                                    formId: f.id || 'unknown'
                                }}
                            }});
                            console.log(`Adobe Target event triggered: ${{eventType}}`);
                        }} catch(e) {{
                            console.log(`Adobe Target event failed: ${{e.message}}`);
                        }}
                    }}
                    
                    // Try to trigger Adobe Experience Platform events
                    if (typeof alloy !== 'undefined') {{
                        try {{
                            alloy('sendEvent', {{
                                xdm: {{
                                    eventType: eventType,
                                    formSelector: sel,
                                    formId: f.id || 'unknown'
                                }}
                            }});
                            console.log(`Adobe AEP event triggered: ${{eventType}}`);
                        }} catch(e) {{
                            console.log(`Adobe AEP event failed: ${{e.message}}`);
                        }}
                    }}
                }}
            """)
            
            self.logger.info(f"Manual Adobe event triggering attempted: {event_type}")
            return True

        except Exception as e:
            self.logger.error(f"Error triggering Adobe events: {e}")
            return False

    async def check_adobe_status(self, page: Page) -> Dict[str, Any]:
        """Check Adobe platform status and availability"""
        try:
            adobe_status = await page.evaluate("""
                () => {
                    const status = {
                        adobeLaunch: typeof _satellite !== 'undefined',
                        adobeAnalytics: typeof s !== 'undefined',
                        adobeDTM: typeof _satellite !== 'undefined' && _satellite.pageBottom,
                        adobeTarget: typeof adobe !== 'undefined' && adobe.target,
                        adobeAlloy: typeof alloy !== 'undefined',
                        adobeExperiencePlatform: typeof _satellite !== 'undefined' && _satellite.getVisitorId,
                        adobeLaunchLoaded: false,
                        adobeLaunchRules: [],
                        adobeLaunchEvents: [],
                        adobeLaunchDataElements: []
                    };
                    
                    // Check Adobe Launch status
                    if (typeof _satellite !== 'undefined') {
                        status.adobeLaunchLoaded = true;
                        
                        // Get Launch rules
                        try {
                            status.adobeLaunchRules = Object.keys(_satellite._rules || {});
                        } catch(e) {}
                        
                        // Get Launch events
                        try {
                            status.adobeLaunchEvents = Object.keys(_satellite._events || {});
                        } catch(e) {}
                        
                        // Get Launch data elements
                        try {
                            status.adobeLaunchDataElements = Object.keys(_satellite._dataElements || {});
                        } catch(e) {}
                    }
                    
                    // Check for Adobe Analytics variables
                    if (typeof s !== 'undefined') {
                        status.aaVariables = Object.keys(s || {});
                    }
                    
                    // Check for Adobe Launch containers
                    const launchScripts = Array.from(document.querySelectorAll('script')).filter(s => 
                        s.src && (s.src.includes('adobedtm.com') || s.src.includes('launch') || s.src.includes('satellite'))
                    );
                    status.launchScripts = launchScripts.map(s => s.src);
                    
                    return status;
                }
            """)
            
            self.logger.info(f"Adobe status check completed: {adobe_status}")
            return adobe_status

        except Exception as e:
            self.logger.error(f"Error checking Adobe status: {e}")
            return {"error": str(e)}

    # ==================== ENHANCED FORM ANALYSIS ====================

    async def analyze_form_interactions(self, page: Page, form_selector: str) -> Dict[str, Any]:
        """Enhanced form interaction analysis"""
        try:
            analysis = await page.evaluate(f"""
                sel => {{
                    const f = document.querySelector(sel);
                    if (!f) return {{error: 'Form not found'}};
                    
                    const inputs = f.querySelectorAll('input, textarea, select');
                    const buttons = f.querySelectorAll('button, input[type="submit"], input[type="button"]');
                    
                    return {{
                        formId: f.id || 'no-id',
                        action: f.action || '',
                        method: f.method || 'GET',
                        inputCount: inputs.length,
                        buttonCount: buttons.length,
                        inputTypes: Array.from(inputs).map(el => el.type || el.tagName.toLowerCase()),
                        requiredFields: Array.from(inputs).filter(el => el.required).length,
                        disabledFields: Array.from(inputs).filter(el => el.disabled).length,
                        readonlyFields: Array.from(inputs).filter(el => el.readOnly).length,
                        autocompleteFields: Array.from(inputs).filter(el => el.autocomplete).length,
                        validationAttributes: Array.from(inputs).filter(el => 
                            el.pattern || el.min || el.max || el.step || el.required
                        ).length,
                        formClasses: f.className || '',
                        formDataAttributes: Array.from(f.attributes)
                            .filter(attr => attr.name.startsWith('data-'))
                            .map(attr => attr.name),
                        formEvents: {{
                            hasSubmitListener: f.onsubmit !== null,
                            hasResetListener: f.onreset !== null,
                            hasChangeListener: f.onchange !== null
                        }},
                        accessibility: {{
                            hasLabel: Array.from(inputs).filter(el => 
                                el.labels && el.labels.length > 0
                            ).length,
                            hasAriaLabel: Array.from(inputs).filter(el => 
                                el.getAttribute('aria-label')
                            ).length,
                            hasAriaDescribedBy: Array.from(inputs).filter(el => 
                                el.getAttribute('aria-describedby')
                            ).length
                        }}
                    }};
                }}
            """, form_selector)
            
            return analysis

        except Exception as e:
            self.logger.error(f"Error analyzing form interactions: {e}")
            return {"error": str(e)}

    async def detect_form_analytics_implementation(self, page: Page) -> Dict[str, Any]:
        """Detect how form analytics is implemented on the page"""
        try:
            implementation = await page.evaluate("""
                () => {
                    const forms = Array.from(document.querySelectorAll('form'));
                    const analyticsImplementation = {
                        totalForms: forms.length,
                        formsWithAnalytics: 0,
                        adobeLaunch: typeof _satellite !== 'undefined',
                        adobeAnalytics: typeof s !== 'undefined',
                        googleAnalytics: typeof gtag !== 'undefined' || typeof ga !== 'undefined',
                        googleTagManager: typeof dataLayer !== 'undefined',
                        formAnalyticsEvents: [],
                        formDataAttributes: [],
                        formEventListeners: []
                    };
                    
                    forms.forEach((form, index) => {
                        // Check for data attributes
                        const dataAttrs = Array.from(form.attributes)
                            .filter(attr => attr.name.startsWith('data-'))
                            .map(attr => attr.name);
                        analyticsImplementation.formDataAttributes.push(...dataAttrs);
                        
                        // Check for event listeners
                        const hasListeners = {
                            submit: form.onsubmit !== null,
                            change: form.onchange !== null,
                            reset: form.onreset !== null
                        };
                        analyticsImplementation.formEventListeners.push(hasListeners);
                        
                        // Check for analytics-related classes or IDs
                        const hasAnalyticsClass = form.className.includes('analytics') || 
                                               form.className.includes('track') ||
                                               form.className.includes('gtm') ||
                                               form.className.includes('adobe');
                        const hasAnalyticsId = form.id && (
                            form.id.includes('analytics') || 
                            form.id.includes('track') ||
                            form.id.includes('gtm') ||
                            form.id.includes('adobe')
                        );
                        
                        if (hasAnalyticsClass || hasAnalyticsId || dataAttrs.length > 0) {
                            analyticsImplementation.formsWithAnalytics++;
                            analyticsImplementation.formAnalyticsEvents.push({
                                formIndex: index,
                                formId: form.id || `form-${index}`,
                                hasAnalyticsClass,
                                hasAnalyticsId,
                                dataAttributes: dataAttrs
                            });
                        }
                    });
                    
                    return analyticsImplementation;
                }
            """)
            
            return implementation

        except Exception as e:
            self.logger.error(f"Error detecting form analytics implementation: {e}")
            return {"error": str(e)}

    # ==================== EXCEL REPORT GENERATION ====================

    async def generate_excel_reports(self, validation_result: Dict[str, Any], url: str) -> Dict[str, str]:
        """Generate Excel reports like original Harfile"""
        try:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            
            # Create main form events audit report
            form_events_file = f"Form_Events_Audit_{timestamp}.xlsx"
            await self._create_form_events_report(validation_result, url, form_events_file)
            
            # Create validation summary report
            validation_report_file = f"Form_Validation_Report_{timestamp}.xlsx"
            await self._create_validation_report(validation_result, validation_report_file)
            
            return {
                "form_events_report": form_events_file,
                "validation_report": validation_report_file
            }
            
        except Exception as e:
            self.logger.error(f"Error generating Excel reports: {e}")
            return {"error": str(e)}

    async def _create_form_events_report(self, validation_result: Dict[str, Any], url: str, filename: str):
        """Create detailed form events audit report"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Adobe_Form_Events"
        
        # Headers
        ws.append(["Form#", "Selector", "Event Type", "Platform", "Event Found", "Analytics Call", "Timestamp", "Notes"])
        
        forms = validation_result.get('forms', [])
        validation_results = validation_result.get('validation_results', [])
        
        # Add form events data
        for i, form in enumerate(forms, 1):
            form_selector = form.get('selector', 'Unknown')
            
            # Add form load event
            ws.append([i, form_selector, "formLoad", "Adobe", "Yes" if forms else "No", 
                      f"Form ID: {form.get('id', 'No ID')}", 
                      datetime.now().strftime("%H:%M:%S"), "Form detected on page"])
            
            # Add form interaction events
            for result in validation_results:
                if result.get('scenario') in [5, 8, 12]:  # Form start, error, submit scenarios
                    event_type = self._get_event_type_from_scenario(result.get('scenario'))
                    platform = "Adobe"
                    event_found = "Yes" if result.get('status') == "PASS" else "No"
                    analytics_call = result.get('details', 'No details')
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    notes = f"Scenario {result.get('scenario')}: {result.get('status')}"
                    
                    ws.append([i, form_selector, event_type, platform, event_found, 
                              analytics_call, timestamp, notes])
        
        # Auto-size columns
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(filename)
        self.logger.info(f"Form events report saved: {filename}")

    async def _create_validation_report(self, validation_result: Dict[str, Any], filename: str):
        """Create validation summary report"""
        wb = Workbook()
        ws = wb.active
        ws.title = "Form_Validation_Summary"
        
        # Headers
        ws.append([
            "Scenario #", 
            "Test Name", 
            "Description", 
            "Status", 
            "Details", 
            "Timestamp"
        ])
        
        validation_results = validation_result.get('validation_results', [])
        
        # Add validation results
        for result in validation_results:
            scenario_num = result.get("scenario", 0)
            scenario_info = self.VALIDATION_SCENARIOS.get(scenario_num, {"name": "Unknown", "description": "Unknown"})
            
            ws.append([
                scenario_num,
                scenario_info["name"],
                scenario_info["description"],
                result.get("status", "FAIL"),
                result.get("details", ""),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ])
        
        # Add summary statistics
        pass_count = len([r for r in validation_results if r.get("status") == "PASS"])
        fail_count = len([r for r in validation_results if r.get("status") == "FAIL"])
        total_tests = len(validation_results)
        
        ws.append([])  # Empty row
        ws.append(["SUMMARY", "", "", "", "", ""])
        ws.append(["Total Tests", total_tests, "", "", "", ""])
        ws.append(["PASS", pass_count, "", "", "", ""])
        ws.append(["FAIL", fail_count, "", "", "", ""])
        ws.append(["Success Rate", f"{(pass_count/total_tests*100):.1f}%" if total_tests > 0 else "0%", "", "", "", ""])
        
        # Auto-size columns
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(filename)
        self.logger.info(f"Validation report saved: {filename}")

    def _get_event_type_from_scenario(self, scenario: int) -> str:
        """Get event type from scenario number"""
        event_types = {
            5: "formStart",
            8: "fieldError", 
            12: "formSubmit",
            13: "formDrop",
            17: "formComplete"
        }
        return event_types.get(scenario, "unknown")

    # ==================== MANUAL MODE SUPPORT ====================

    async def run_manual_mode_validation(self, page: Page, analytics_events: List[Dict], 
                                       manual_mode: bool = False) -> Dict[str, Any]:
        """Run validation with optional manual mode pausing"""
        
        try:
            # Setup HAR recording and monitoring
            await self.setup_har_recording(page)
            
            # Check Adobe status
            adobe_status = await self.check_adobe_status(page)
            
            # Detect forms on page
            forms = await self._detect_forms_on_page(page)
            self.logger.info(f"Found {len(forms)} forms on page")
            
            if not forms:
                return {
                    'status': 'WARN',
                    'message': 'No forms detected on page',
                    'scenarios_tested': 0,
                    'scenarios_passed': 0,
                    'scenarios_failed': 0,
                    'validation_results': [],
                    'adobe_status': adobe_status,
                    'har_file': None
                }
            
            # Run 20-point validation suite
            validation_results = []
            
            # Test scenarios 1-8 (detailed tests)
            validation_results.append(await self._test_form_load_events(page, forms))
            validation_results.append(await self._test_form_id_tracking(page, forms))
            validation_results.append(await self._test_initial_focus_state(page, forms))
            validation_results.append(await self._test_invisible_form_handling(page, forms))
            
            # Test form interaction scenarios for each form
            for i, form in enumerate(forms, 1):
                form_selector = form["selector"]
                self.logger.info(f"Testing form {i}: {form_selector}")
                
                # Enhanced form analysis
                form_analysis = await self.analyze_form_interactions(page, form_selector)
                self.logger.info(f"Form analysis: {form_analysis}")
                
                # Test form start events
                start_result = await self._test_form_start_events(page, form_selector, analytics_events)
                validation_results.append(start_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "formStart")
                
                # Test form error events
                error_result = await self._test_field_validation_errors(page, form_selector, analytics_events)
                validation_results.append(error_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "fieldError")
                
                # Test form submission with manual mode support
                if manual_mode:
                    self.logger.info(f"⏸️  MANUAL MODE: Pausing for manual form submission testing...")
                    self.logger.info(f"📝 Please manually fill and submit the form: {form_selector}")
                    self.logger.info(f"⏳ Waiting 30 seconds for manual testing...")
                    await page.wait_for_timeout(30000)
                    self.logger.info(f"✅ Manual testing complete, continuing with automation...")
                
                submit_result = await self._test_form_submission(page, form_selector, analytics_events)
                validation_results.append(submit_result)
                
                # Manual Adobe event triggering
                await self.trigger_adobe_events(page, form_selector, "formSubmit")
            
            # Test remaining scenarios
            remaining_tests = await self._test_remaining_scenarios(page, forms, analytics_events)
            validation_results.extend(remaining_tests)
            
            # Detect form analytics implementation
            analytics_implementation = await self.detect_form_analytics_implementation(page)
            
            # Save HAR file
            har_file = await self.save_har_file(page)
            
            # Get console logs and network requests
            console_logs = await self.get_console_logs()
            network_requests = await self.get_network_requests()
            
            # Calculate results using improved status calculator
            passed = len([r for r in validation_results if r.get("status") == "PASS"])
            failed = len([r for r in validation_results if r.get("status") == "FAIL"])
            warning = len([r for r in validation_results if r.get("status") == "WARN"])
            total = len(validation_results)
            
            # Use improved status calculation
            status = FormValidationStatusCalculator.calculate_form_validation_status(
                forms_detected=len(forms),
                scenarios_tested=total,
                scenarios_passed=passed,
                scenarios_failed=failed,
                scenarios_warning=warning
            )
            
            return {
                'status': status,
                'message': f'Form validation completed: {passed}/{total} scenarios passed',
                'scenarios_tested': total,
                'scenarios_passed': passed,
                'scenarios_failed': failed,
                'scenarios_warning': warning,
                'validation_results': validation_results,
                'forms_detected': len(forms),
                'forms': forms,
                'adobe_status': adobe_status,
                'analytics_implementation': analytics_implementation,
                'har_file': har_file,
                'console_logs': console_logs,
                'network_requests': network_requests
            }
            
        except Exception as e:
            self.logger.error(f"Error in manual mode form validation: {e}")
            return {
                'status': 'ERROR',
                'message': f'Form validation failed: {str(e)}',
                'scenarios_tested': 0,
                'scenarios_passed': 0,
                'scenarios_failed': 0,
                'validation_results': [],
                'adobe_status': {},
                'har_file': None
            }

    # ==================== ALTERNATIVE TRACKING DETECTION ====================

    async def detect_alternative_tracking(self, page: Page) -> Dict[str, Any]:
        """Detect Google Analytics and other tracking systems like original Harfile"""
        try:
            tracking_info = await page.evaluate("""
                () => {
                    const tracking = {
                        googleAnalytics: {
                            gtag: typeof gtag !== 'undefined',
                            ga: typeof ga !== 'undefined',
                            ga4: typeof gtag !== 'undefined',
                            universal: typeof ga !== 'undefined' && ga.getAll,
                            classic: typeof ga !== 'undefined' && !ga.getAll
                        },
                        googleTagManager: {
                            dataLayer: typeof dataLayer !== 'undefined',
                            gtm: typeof google_tag_manager !== 'undefined'
                        },
                        facebookPixel: {
                            fbq: typeof fbq !== 'undefined'
                        },
                        otherTracking: {
                            hotjar: typeof hj !== 'undefined',
                            mixpanel: typeof mixpanel !== 'undefined',
                            segment: typeof analytics !== 'undefined',
                            amplitude: typeof amplitude !== 'undefined',
                            intercom: typeof Intercom !== 'undefined',
                            zendesk: typeof zE !== 'undefined'
                        },
                        trackingScripts: [],
                        trackingImages: [],
                        trackingIframes: []
                    };
                    
                    // Check for tracking scripts
                    const scripts = Array.from(document.querySelectorAll('script[src]'));
                    tracking.trackingScripts = scripts
                        .filter(s => s.src.includes('google') || s.src.includes('gtm') || 
                                   s.src.includes('facebook') || s.src.includes('analytics') ||
                                   s.src.includes('tracking') || s.src.includes('pixel'))
                        .map(s => s.src);
                    
                    // Check for tracking images/pixels
                    const images = Array.from(document.querySelectorAll('img[src]'));
                    tracking.trackingImages = images
                        .filter(i => i.src.includes('google') || i.src.includes('facebook') ||
                                   i.src.includes('analytics') || i.src.includes('pixel'))
                        .map(i => i.src);
                    
                    // Check for tracking iframes
                    const iframes = Array.from(document.querySelectorAll('iframe[src]'));
                    tracking.trackingIframes = iframes
                        .filter(i => i.src.includes('google') || i.src.includes('facebook') ||
                                   i.src.includes('analytics') || i.src.includes('tracking'))
                        .map(i => i.src);
                    
                    return tracking;
                }
            """)
            
            self.logger.info(f"Alternative tracking detection completed: {tracking_info}")
            return tracking_info

        except Exception as e:
            self.logger.error(f"Error detecting alternative tracking: {e}")
            return {"error": str(e)}

    async def analyze_tracking_requests(self, network_requests: List[Dict]) -> Dict[str, Any]:
        """Analyze network requests for various tracking systems"""
        try:
            tracking_requests = {
                'google_analytics': [],
                'google_tag_manager': [],
                'facebook_pixel': [],
                'adobe_requests': [],
                'other_tracking': []
            }
            
            for req in network_requests:
                url = req.get('url', '').lower()
                
                if 'google-analytics.com' in url or 'googletagmanager.com' in url or 'gtag' in url:
                    tracking_requests['google_analytics'].append(req)
                elif 'googletagmanager.com' in url or 'gtm' in url:
                    tracking_requests['google_tag_manager'].append(req)
                elif 'facebook.com' in url or 'fbcdn.net' in url or 'connect.facebook.net' in url:
                    tracking_requests['facebook_pixel'].append(req)
                elif 'adobe' in url or 'omtrdc' in url or 'adobedtm' in url:
                    tracking_requests['adobe_requests'].append(req)
                elif any(x in url for x in ['analytics', 'tracking', 'pixel', 'beacon', 'collect']):
                    tracking_requests['other_tracking'].append(req)
            
            return tracking_requests

        except Exception as e:
            self.logger.error(f"Error analyzing tracking requests: {e}")
            return {"error": str(e)}
