#!/usr/bin/env python3
"""
Comprehensive Category Validator - Validates all audit categories as per user requirements
Implements validation logic based on existing scroll_logic/ and Audit/ implementations

Categories Validated:
1. Analytics Code (AppMeasurement.js, Launch Containers, Legacy DTM, Page Name, RSID, Multiple Server Calls, Tag Manager)
2. Technical Recommendation (Error Page 404)
3. Form Tracking (Discovery, Load, Start, Errors, Abandonment, Completion)
4. Interaction Tracking (Scroll Event Detection)
"""

import re
import logging
import json
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs
from playwright.async_api import Page
from services.form_validation_service import FormValidationService
from utils.database_formatters import DatabaseFormatter

logger = logging.getLogger(__name__)

class ComprehensiveCategoryValidator:
    """Comprehensive validator for all audit categories"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.form_validator = FormValidationService()
        
    async def validate_all_categories(self, page: Page, page_content: str, 
                                     console_logs: List[Dict], network_requests: List[Dict],
                                     analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate all categories and return comprehensive results with issues list
        """
        
        validation_results = {
            'categories': {},
            'all_issues': [],  # Comprehensive list of all issues found
            'summary': {
                'total_checks': 0,
                'passed_checks': 0,
                'failed_checks': 0,
                'warning_checks': 0
            }
        }
        
        # 1. Analytics Code Category
        analytics_code = await self._validate_analytics_code(page, page_content, network_requests, analytics_events)
        validation_results['categories']['analytics_code'] = analytics_code
        validation_results['all_issues'].extend(analytics_code.get('issues', []))
        
        # 2. Technical Recommendation Category  
        technical_rec = await self._validate_technical_recommendation(page, page_content, analytics_events)
        validation_results['categories']['technical_recommendation'] = technical_rec
        validation_results['all_issues'].extend(technical_rec.get('issues', []))
        
        # 3. Form Tracking Category
        form_tracking = await self._validate_form_tracking(page, analytics_events)
        validation_results['categories']['form_tracking'] = form_tracking
        validation_results['all_issues'].extend(form_tracking.get('issues', []))
        
        # 4. Interaction Tracking Category
        interaction_tracking = await self._validate_interaction_tracking(page, analytics_events)
        validation_results['categories']['interaction_tracking'] = interaction_tracking
        validation_results['all_issues'].extend(interaction_tracking.get('issues', []))

        
        # Calculate summary
        for category_results in validation_results['categories'].values():
            for check in category_results.get('checks', []):
                validation_results['summary']['total_checks'] += 1
                status = check.get('status', 'UNKNOWN')
                if status == 'PASS':
                    validation_results['summary']['passed_checks'] += 1
                elif status == 'FAIL':
                    validation_results['summary']['failed_checks'] += 1
                elif status == 'WARN':
                    validation_results['summary']['warning_checks'] += 1
        
        return validation_results
    
    async def _validate_analytics_code(self, page: Page, page_content: str, 
                                      network_requests: List[Dict], 
                                      analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Analytics Code category using enhanced detection from analytics_code.py:
        - AppMeasurement.js
        - No. Of. Launch Containers
        - Legacy DTM
        - Page Name Detection
        - No. Of. Suite IDs / RSID
        - Multiple Server Call Check
        - Tag Manager Detection
        - Hierarchy (hier1) and Language Props
        """
        
        result = {
            'category': 'Analytics Code',
            'checks': [],
            'issues': []
        }
        
        # Use enhanced detection logic from analytics_code.py
        enhanced_check = await self._check_enhanced_analytics_presence(page, page_content, network_requests, analytics_events)
        result['checks'].append(enhanced_check)
        
        # Convert enhanced results to individual checks for backward compatibility
        if enhanced_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Analytics Code Presence',
                'severity': enhanced_check['status'],
                'issue': enhanced_check['issue'],
                'evidence': enhanced_check['evidence'],
                'recommendation': enhanced_check['recommendation']
            })
        
        # 1. AppMeasurement.js Detection (Enhanced)
        appmeasurement_check = await self._check_appmeasurement_enhanced(page, page_content, network_requests)
        result['checks'].append(appmeasurement_check)
        if appmeasurement_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'AppMeasurement.js',
                'severity': appmeasurement_check['status'],
                'issue': appmeasurement_check['issue'],
                'evidence': appmeasurement_check['evidence'],
                'recommendation': appmeasurement_check['recommendation']
            })
        
        # 2. Launch Containers Detection (Enhanced)
        launch_check = await self._check_launch_containers_enhanced(page, page_content, network_requests)
        result['checks'].append(launch_check)
        if launch_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'No. Of. Launch Containers',
                'severity': launch_check['status'],
                'issue': launch_check['issue'],
                'evidence': launch_check['evidence'],
                'recommendation': launch_check['recommendation']
            })
        
        # 3. Legacy DTM Detection (Enhanced)
        dtm_check = await self._check_legacy_dtm_enhanced(page_content, network_requests)
        result['checks'].append(dtm_check)
        if dtm_check['status'] == 'WARN':  # DTM is a warning issue
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Legacy DTM',
                'severity': dtm_check['status'],
                'issue': dtm_check['issue'],
                'evidence': dtm_check['evidence'],
                'recommendation': dtm_check['recommendation']
            })
        
        # 4. Page Name Detection (Enhanced)
        pagename_check = await self._check_page_name_enhanced(analytics_events, network_requests)
        result['checks'].append(pagename_check)
        if pagename_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Page Name Detection',
                'severity': pagename_check['status'],
                'issue': pagename_check['issue'],
                'evidence': pagename_check['evidence'],
                'recommendation': pagename_check['recommendation']
            })
        
        # 5. Suite IDs / RSID Detection (Enhanced)
        rsid_check = await self._check_rsids_enhanced(analytics_events, network_requests)
        result['checks'].append(rsid_check)
        if rsid_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'No. Of. Suite IDs / RSID',
                'severity': rsid_check['status'],
                'issue': rsid_check['issue'],
                'evidence': rsid_check['evidence'],
                'recommendation': rsid_check['recommendation']
            })
        
        # 6. Multiple Server Call Check (Enhanced)
        server_call_check = await self._check_multiple_server_calls_enhanced(analytics_events, network_requests)
        result['checks'].append(server_call_check)
        if server_call_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Multiple Server Call Check',
                'severity': server_call_check['status'],
                'issue': server_call_check['issue'],
                'evidence': server_call_check['evidence'],
                'recommendation': server_call_check['recommendation']
            })
        
        # 7. Tag Manager Detection
        tag_manager_check = await self._check_tag_managers(page, page_content, network_requests)
        result['checks'].append(tag_manager_check)
        if tag_manager_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Analytics Code',
                'type': 'Tag Manager Detection',
                'severity': tag_manager_check['status'],
                'issue': tag_manager_check['issue'],
                'evidence': tag_manager_check['evidence'],
                'recommendation': tag_manager_check['recommendation']
            })

        
        return result

    # ===== ENHANCED DETECTION METHODS FROM analytics_code.py =====
    
    async def _check_enhanced_analytics_presence(self, page: Page, page_content: str, 
                                               network_requests: List[Dict], analytics_events: List[Dict]) -> Dict[str, Any]:
        """Enhanced analytics presence detection based on analytics_code.py logic"""
        
        result = {
            'type': 'Analytics Code Presence',
            'status': 'FAIL',
            'issue': 'No analytics tracking detected',
            'evidence': [],
            'recommendation': 'Implement proper analytics tracking code'
        }
        
        try:
            # Check for /b/ss/ requests (Adobe Analytics beacon)
            bss_requests = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
            if bss_requests:
                result['status'] = 'PASS'
                result['issue'] = 'Adobe Analytics tracking detected'
                result['evidence'].append(f'Found {len(bss_requests)} b/ss/ requests')
                result['recommendation'] = 'Analytics tracking is properly implemented'
                return result
            
            # Check for Adobe Launch Container
            launch_requests = [req for req in network_requests 
                              if 'assets.adobedtm.com' in req.get('url', '') or 'assets.adobe.com' in req.get('url', '')]
            if launch_requests:
                result['status'] = 'PASS'
                result['issue'] = 'Adobe Launch container detected'
                result['evidence'].append(f'Found {len(launch_requests)} Launch container requests')
                result['recommendation'] = 'Adobe Launch container is properly implemented'
                return result
            
            # Check for AppMeasurement in page source
            if re.search(r'AppMeasurement\.min\.js', page_content, re.IGNORECASE):
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement script detected'
                result['evidence'].append('AppMeasurement.min.js script reference found')
                result['recommendation'] = 'AppMeasurement is properly implemented'
                return result
            
            # Check for Launch container in page source
            if re.search(r'launch-[a-zA-Z0-9]+\.min\.js', page_content, re.IGNORECASE):
                result['status'] = 'PASS'
                result['issue'] = 'Adobe Launch container script detected'
                result['evidence'].append('Adobe Launch container script found')
                result['recommendation'] = 'Adobe Launch container is properly implemented'
                return result
            
            # Check for DTM in page source
            if re.search(r'satelliteLib-[a-zA-Z0-9]+\.js', page_content, re.IGNORECASE):
                result['status'] = 'PASS'
                result['issue'] = 'Legacy DTM detected (should migrate to Launch)'
                result['evidence'].append('Legacy DTM satelliteLib script found')
                result['recommendation'] = 'Migrate from DTM to Adobe Launch'
                return result
            
            # Check JavaScript objects
            js_check = await page.evaluate("""
                () => {
                    return {
                        hasS: typeof window.s !== 'undefined',
                        hasSatellite: typeof window._satellite !== 'undefined',
                        hasAppMeasurement: typeof window.AppMeasurement !== 'undefined'
                    }
                }
            """)
            
            if js_check['hasS'] or js_check['hasAppMeasurement']:
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement JavaScript objects detected'
                result['evidence'].append('AppMeasurement JavaScript objects found')
                result['recommendation'] = 'AppMeasurement is properly implemented'
                return result
            
            if js_check['hasSatellite']:
                result['status'] = 'PASS'
                result['issue'] = 'Adobe Launch _satellite object detected'
                result['evidence'].append('Adobe Launch _satellite object found')
                result['recommendation'] = 'Adobe Launch is properly implemented'
                return result
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_appmeasurement_enhanced(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced AppMeasurement detection based on analytics_code.py logic"""
        
        result = {
            'type': 'AppMeasurement.js',
            'status': 'FAIL',
            'issue': 'AppMeasurement not detected',
            'evidence': [],
            'recommendation': 'Implement AppMeasurement.js tracking'
        }
        
        try:
            # Check for /b/ss/ requests
            bss_requests = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
            if bss_requests:
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement tracking detected'
                result['evidence'].append(f'Found {len(bss_requests)} b/ss/ requests')
                result['recommendation'] = 'AppMeasurement is properly implemented'
                return result
            
            # Check for AppMeasurement script in page source
            if re.search(r'AppMeasurement\.min\.js', page_content, re.IGNORECASE):
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement script detected'
                result['evidence'].append('AppMeasurement.min.js script reference found')
                result['recommendation'] = 'AppMeasurement is properly implemented'
                return result
            
            # Check for s.account, s.trackingServer configuration
            config_matches = re.findall(r's\.(account|trackingServer)\s*=\s*["\']([^"\']+)["\']', page_content, re.IGNORECASE)
            if config_matches:
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement configuration detected'
                result['evidence'].append('AppMeasurement configuration found (s.account, s.trackingServer)')
                result['recommendation'] = 'AppMeasurement is properly configured'
                return result
            
            # Check JavaScript objects
            js_check = await page.evaluate("""
                () => {
                    return {
                        hasS: typeof window.s !== 'undefined',
                        hasAppMeasurement: typeof window.AppMeasurement !== 'undefined'
                    }
                }
            """)
            
            if js_check['hasS'] or js_check['hasAppMeasurement']:
                result['status'] = 'PASS'
                result['issue'] = 'AppMeasurement JavaScript objects detected'
                result['evidence'].append('AppMeasurement JavaScript objects found')
                result['recommendation'] = 'AppMeasurement is properly implemented'
                return result
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_launch_containers_enhanced(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced Launch container detection based on analytics_code.py logic"""
        
        result = {
            'type': 'No. Of. Launch Containers',
            'status': 'FAIL',
            'issue': 'Adobe Launch container not detected',
            'evidence': [],
            'recommendation': 'Implement Adobe Launch container'
        }
        
        try:
            # Check for Launch container scripts
            launch_matches = re.findall(r'launch-[a-zA-Z0-9]+\.min\.js', page_content, re.IGNORECASE)
            if launch_matches:
                result['status'] = 'PASS'
                result['issue'] = f'Adobe Launch container detected ({len(launch_matches)} containers)'
                result['evidence'].append(f'Found {len(launch_matches)} Adobe Launch container scripts')
                result['recommendation'] = 'Adobe Launch container is properly implemented'
                return result
            
            # Check for Launch container URLs
            launch_requests = [req for req in network_requests 
                              if 'assets.adobedtm.com' in req.get('url', '') or 'assets.adobe.com' in req.get('url', '')]
            if launch_requests:
                result['status'] = 'PASS'
                result['issue'] = f'Adobe Launch container detected ({len(launch_requests)} requests)'
                result['evidence'].append(f'Found {len(launch_requests)} Launch container requests')
                result['recommendation'] = 'Adobe Launch container is properly implemented'
                return result
            
            # Check for _satellite object
            satellite_present = await page.evaluate("() => typeof window._satellite !== 'undefined'")
            if satellite_present:
                result['status'] = 'PASS'
                result['issue'] = 'Adobe Launch _satellite object detected'
                result['evidence'].append('_satellite object present in window')
                result['recommendation'] = 'Adobe Launch is properly implemented'
                return result
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_legacy_dtm_enhanced(self, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced Legacy DTM detection based on analytics_code.py logic"""
        
        result = {
            'type': 'Legacy DTM',
            'status': 'PASS',
            'issue': 'No legacy DTM detected',
            'evidence': [],
            'recommendation': 'Good - no legacy DTM found'
        }
        
        try:
            # Check for DTM scripts in page source
            dtm_matches = re.findall(r'satelliteLib-[a-zA-Z0-9]+\.js', page_content, re.IGNORECASE)
            if dtm_matches:
                result['status'] = 'WARN'
                result['issue'] = f'Legacy DTM detected ({len(dtm_matches)} scripts)'
                result['evidence'].append(f'Found {len(dtm_matches)} DTM satelliteLib scripts')
                result['recommendation'] = 'Migrate from DTM to Adobe Launch - DTM is deprecated'
                return result
            
            # Check for DTM in network requests
            dtm_requests = [req for req in network_requests if 'satelliteLib' in req.get('url', '')]
            if dtm_requests:
                result['status'] = 'WARN'
                result['issue'] = f'Legacy DTM detected ({len(dtm_requests)} requests)'
                result['evidence'].append(f'Found {len(dtm_requests)} DTM requests')
                result['recommendation'] = 'Migrate from DTM to Adobe Launch - DTM is deprecated'
                return result
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_page_name_enhanced(self, analytics_events: List[Dict], network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced PageName detection based on analytics_code.py logic"""
        
        result = {
            'type': 'Page Name Detection',
            'status': 'FAIL',
            'issue': 'PageName not detected',
            'evidence': [],
            'recommendation': 'Add pageName to your tracking'
        }
        
        try:
            pagenames_found = []
            
            # Check network requests for pageName parameters
            for req in network_requests:
                url = req.get('url', '')
                if '/b/ss/' in url:
                    # Check for pageName in query parameters
                    if 'pageName=' in url:
                        pagename_match = re.search(r'pageName=([^&]+)', url)
                        if pagename_match:
                            pagename = pagename_match.group(1)
                            pagenames_found.append(pagename)
                    elif 'gn=' in url:
                        gn_match = re.search(r'gn=([^&]+)', url)
                        if gn_match:
                            pagename = gn_match.group(1)
                            pagenames_found.append(pagename)
            
            if pagenames_found:
                result['status'] = 'PASS'
                result['issue'] = f'PageName detected: {pagenames_found[0]}'
                result['evidence'].append(f'Found pageName: {pagenames_found[0]}')
                result['recommendation'] = 'PageName is properly set'
            else:
                result['status'] = 'FAIL'
                result['issue'] = 'No pageName detected for analytics reporting'
                result['evidence'].append('No pageName parameter found in analytics requests')
                result['recommendation'] = 'Ensure pageName is set for analytics reporting'
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_rsids_enhanced(self, analytics_events: List[Dict], network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced RSID detection based on analytics_code.py logic"""
        
        result = {
            'type': 'No. Of. Suite IDs / RSID',
            'status': 'PASS',
            'issue': 'RSID detection completed',
            'evidence': [],
            'recommendation': 'RSID configuration is optimal'
        }
        
        try:
            rsids_found = set()
            
            # Check network requests for RSIDs
            for req in network_requests:
                url = req.get('url', '')
                if '/b/ss/' in url:
                    # Extract RSID from URL path
                    match = re.search(r'/b/ss/([^/]+)/', url)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
            
            if len(rsids_found) == 0:
                result['status'] = 'FAIL'
                result['issue'] = 'No RSID detected'
                result['evidence'].append('No RSID found in analytics requests')
                result['recommendation'] = 'Ensure RSID is properly configured'
            elif len(rsids_found) == 1:
                result['status'] = 'PASS'
                result['issue'] = f'Single RSID detected: {list(rsids_found)[0]}'
                result['evidence'].append(f'Found 1 RSID: {list(rsids_found)[0]}')
                result['recommendation'] = 'Single RSID configuration is optimal'
            else:
                result['status'] = 'WARN'
                result['issue'] = f'Multiple RSIDs detected: {len(rsids_found)}'
                result['evidence'].append(f'Found {len(rsids_found)} RSIDs: {list(rsids_found)}')
                result['recommendation'] = 'Each environment should send to only ONE RSID. Verify each RSID is correct and remove unexpected duplicates'
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    async def _check_multiple_server_calls_enhanced(self, analytics_events: List[Dict], network_requests: List[Dict]) -> Dict[str, Any]:
        """Enhanced multiple server call detection based on analytics_code.py logic"""
        
        result = {
            'type': 'Multiple Server Call Check',
            'status': 'PASS',
            'issue': 'Single beacon detected - optimal configuration',
            'evidence': [],
            'recommendation': 'Analytics configuration is optimal'
        }
        
        try:
            from datetime import datetime
            
            # Track b/ss/ calls with timestamps
            ss_call_timestamps = []
            page_load_start = datetime.now()  # This should be actual page load time
            
            for req in network_requests:
                url = req.get('url', '')
                if '/b/ss/' in url:
                    timestamp = datetime.now()
                    ss_call_timestamps.append((url, timestamp))
            
            if len(ss_call_timestamps) <= 1:
                result['status'] = 'PASS'
                result['issue'] = 'Single beacon detected - optimal configuration'
                result['evidence'].append('Only 1 analytics beacon detected')
                result['recommendation'] = 'Analytics configuration is optimal'
            else:
                # Analyze multiple calls
                early_beacons = []
                for i, (url, timestamp) in enumerate(ss_call_timestamps):
                    time_since_load = (timestamp - page_load_start).total_seconds()
                    if time_since_load <= 3.0:
                        early_beacons.append(i)
                
                if len(early_beacons) > 1:
                    result['status'] = 'FAIL'
                    result['issue'] = 'Multiple page view beacons firing on initial load'
                    result['evidence'].append(f'Found {len(early_beacons)} beacons within 3 seconds of page load')
                    result['recommendation'] = 'CRITICAL: Multiple s.t() calls detected. Check for duplicate Adobe Launch rules or multiple script tags loading AppMeasurement'
                else:
                    result['status'] = 'WARN'
                    result['issue'] = 'Multiple beacons detected - may be intentional'
                    result['evidence'].append(f'Found {len(ss_call_timestamps)} total beacons')
                    result['recommendation'] = 'Verify that additional beacons are intentional (interaction tracking, etc.)'
                
        except Exception as e:
            result['status'] = 'UNKNOWN'
            result['issue'] = f'Error during analysis: {str(e)}'
            result['recommendation'] = 'Manual review required'
        
        return result

    
    async def _validate_technical_recommendation(self, page: Page, page_content: str, 
                                                analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Technical Recommendation category:
        - Error Page 404
        """
        
        result = {
            'category': 'Technical Recommendation',
            'checks': [],
            'issues': []
        }
        
        # Error Page 404 Check
        error_page_check = await self._check_error_page_404(page, page_content, analytics_events)
        result['checks'].append(error_page_check)
        if error_page_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Technical Recommendation',
                'type': 'Error Page 404',
                'severity': error_page_check['status'],
                'issue': error_page_check['issue'],
                'evidence': error_page_check['evidence'],
                'recommendation': error_page_check['recommendation']
            })
        
        return result
    
    async def _validate_form_tracking(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Form Tracking category using comprehensive 20-point validation suite
        """
        
        result = {
            'category': 'Form Tracking',
            'checks': [],
            'issues': []
        }
        
        try:
            # Use the enhanced form validation service
            validation_result = await self.form_validator.run_comprehensive_form_validation(page, analytics_events)
            
            # Process validation results
            result['validation_summary'] = {
                'status': validation_result.get('status', 'UNKNOWN'),
                'forms_detected': validation_result.get('forms_detected', 0),
                'scenarios_tested': validation_result.get('scenarios_tested', 0),
                'scenarios_passed': validation_result.get('scenarios_passed', 0),
                'scenarios_failed': validation_result.get('scenarios_failed', 0)
            }
            
            # Add individual scenario results as checks
            for scenario_result in validation_result.get('validation_results', []):
                check = {
                    'type': f"Scenario {scenario_result.get('scenario', 'Unknown')}",
                    'status': scenario_result.get('status', 'UNKNOWN'),
                    'issue': scenario_result.get('details', ''),
                    'evidence': [scenario_result.get('details', '')],
                    'recommendation': self._get_scenario_recommendation(scenario_result.get('scenario', 0))
                }
                result['checks'].append(check)
                
                if scenario_result.get('status') == 'FAIL':
                    result['issues'].append({
                        'category': 'Form Tracking',
                        'type': f"Scenario {scenario_result.get('scenario', 'Unknown')}",
                        'severity': 'FAIL',
                        'issue': scenario_result.get('details', ''),
                        'evidence': [scenario_result.get('details', '')],
                        'recommendation': self._get_scenario_recommendation(scenario_result.get('scenario', 0))
                    })
            
            # Add overall recommendations
            recommendations = self.form_validator._generate_form_recommendations(
                validation_result.get('validation_results', [])
            )
            result['recommendations'] = DatabaseFormatter.format_recommendations(recommendations)
            
        except Exception as e:
            self.logger.error(f"Error in form tracking validation: {e}")
            result['checks'].append({
                'type': 'Form Validation Error',
                'status': 'ERROR',
                'issue': f'Form validation failed: {str(e)}',
                'evidence': [f'Error: {str(e)}'],
                'recommendation': 'Manual review required'
            })
            result['issues'].append({
                'category': 'Form Tracking',
                'type': 'Validation Error',
                'severity': 'ERROR',
                'issue': f'Form validation failed: {str(e)}',
                'evidence': [f'Error: {str(e)}'],
                'recommendation': 'Manual review required'
            })
        
        return result
    
    def _get_scenario_recommendation(self, scenario_id: int) -> str:
        """Get recommendation for specific scenario"""
        recommendations = {
            1: "Implement form load event tracking using Adobe Launch or AppMeasurement",
            2: "Ensure all forms have unique IDs for proper tracking",
            3: "Verify forms are ready for user interaction before tracking",
            4: "Ensure hidden forms don't trigger analytics events",
            5: "Implement form start event tracking when users first interact with forms",
            6: "Ensure each form interaction has a unique identifier",
            7: "Implement debounce logic to prevent duplicate events",
            8: "Set up field validation error tracking for better user experience insights",
            9: "Implement required field validation tracking",
            10: "Set up multi-step form validation tracking",
            11: "Implement autofill error tracking",
            12: "Implement form submission event tracking to measure conversion rates",
            13: "Set up form abandonment tracking",
            14: "Ensure multiple forms are handled correctly",
            15: "Implement partial completion tracking",
            16: "Set up multi-step form abandonment tracking",
            17: "Implement form completion event tracking",
            18: "Ensure multiple forms on same page are handled correctly",
            19: "Implement individual step completion tracking for multi-step forms",
            20: "Verify error-free submission tracking"
        }
        return recommendations.get(scenario_id, "Review form analytics implementation")
    
    async def _validate_interaction_tracking(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Validate Interaction Tracking category:
        - Scroll Event Detection
        """
        
        result = {
            'category': 'Interaction Tracking',
            'checks': [],
            'issues': []
        }
        
        # Scroll Event Detection (using logic from scroll_logic/)
        scroll_check = await self._check_scroll_events(page, analytics_events)
        result['checks'].append(scroll_check)
        if scroll_check['status'] != 'PASS':
            result['issues'].append({
                'category': 'Interaction Tracking',
                'type': 'Scroll Event Detection',
                'severity': scroll_check['status'],
                'issue': scroll_check['issue'],
                'evidence': scroll_check['evidence'],
                'recommendation': scroll_check['recommendation']
            })
        
        return result
    
    # ==================== ANALYTICS CODE CHECK IMPLEMENTATIONS ====================
    
    async def _check_appmeasurement(self, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for AppMeasurement.js presence"""
        
        # Check for AppMeasurement.js in page source
        has_appmeasurement = bool(re.search(r'AppMeasurement(\.min)?\.js', page_content, re.IGNORECASE))
        
        # Check for b/ss/ requests (AppMeasurement signature)
        bss_requests = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
        has_bss_requests = len(bss_requests) > 0
        
        # Check for s.account configuration
        has_config = bool(re.search(r's\.(account|trackingServer)\s*=', page_content, re.IGNORECASE))
        
        if has_appmeasurement or has_bss_requests or has_config:
            return {
                'check': 'AppMeasurement.js',
                'status': 'PASS',
                'issue': None,
                'evidence': [
                    f"AppMeasurement script: {'Yes' if has_appmeasurement else 'No'}",
                    f"b/ss/ requests: {len(bss_requests)}",
                    f"Configuration found: {'Yes' if has_config else 'No'}"
                ],
                'recommendation': 'AppMeasurement.js is properly implemented'
            }
        else:
            return {
                'check': 'AppMeasurement.js',
                'status': 'FAIL',
                'issue': 'AppMeasurement.js not detected on page',
                'evidence': ['No AppMeasurement script reference', 'No b/ss/ requests', 'No s.account configuration'],
                'recommendation': 'Implement AppMeasurement.js for Adobe Analytics tracking'
            }
    
    async def _check_launch_containers(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for Adobe Launch containers"""
        
        # Check for Launch script in page source
        launch_scripts = re.findall(r'launch-[a-zA-Z0-9-]+\.min\.js', page_content, re.IGNORECASE)
        
        # Check for Launch network requests
        launch_requests = [req for req in network_requests 
                          if 'assets.adobedtm.com' in req.get('url', '') or 'assets.adobe.com' in req.get('url', '')]
        
        # Check for _satellite object
        try:
            has_satellite = await page.evaluate("() => typeof window._satellite !== 'undefined'")
        except:
            has_satellite = False
        
        container_count = len(set(launch_scripts))
        
        if container_count > 0 or len(launch_requests) > 0 or has_satellite:
            status = 'WARN' if container_count > 1 else 'PASS'
            issue = f"Multiple Launch containers detected ({container_count})" if container_count > 1 else None
            
            return {
                'check': 'Launch Containers',
                'status': status,
                'issue': issue,
                'evidence': [
                    f"Container count: {container_count}",
                    f"Launch requests: {len(launch_requests)}",
                    f"_satellite object: {'Present' if has_satellite else 'Not found'}"
                ],
                'recommendation': 'Use only one Launch container per environment' if container_count > 1 else 'Launch container properly configured'
            }
        else:
            return {
                'check': 'Launch Containers',
                'status': 'WARN',
                'issue': 'No Adobe Launch container detected',
                'evidence': ['No Launch scripts found', 'No Launch requests', '_satellite object not present'],
                'recommendation': 'Consider implementing Adobe Launch for tag management'
            }
    
    async def _check_legacy_dtm(self, page_content: str) -> Dict[str, Any]:
        """Check for Legacy DTM (should migrate to Launch)"""
        
        # Check for satelliteLib (legacy DTM)
        dtm_scripts = re.findall(r'satelliteLib-[a-zA-Z0-9-]+\.js', page_content, re.IGNORECASE)
        
        if len(dtm_scripts) > 0:
            return {
                'check': 'Legacy DTM',
                'status': 'WARN',
                'issue': 'Legacy DTM detected - should migrate to Adobe Launch',
                'evidence': [f"DTM scripts found: {len(dtm_scripts)}"],
                'recommendation': 'Migrate from DTM to Adobe Launch for better performance and modern features'
            }
        else:
            return {
                'check': 'Legacy DTM',
                'status': 'PASS',
                'issue': None,
                'evidence': ['No legacy DTM detected'],
                'recommendation': 'Using modern tag management solution'
            }
    
    async def _check_page_name(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for meaningful pageName in analytics calls"""
        
        pagenames_found = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Parse URL parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for gn or pageName parameter
                if 'gn' in params:
                    pagenames_found.append(params['gn'][0])
                elif 'pageName' in params:
                    pagenames_found.append(params['pageName'][0])
                
                # Check POST data if available
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    if 'pageName' in post_data:
                        pagenames_found.append(post_data['pageName'])
                    if 'gn' in post_data:
                        pagenames_found.append(post_data['gn'])
        
        # Check if pageName is meaningful (not just URL or generic)
        meaningful_names = [name for name in pagenames_found 
                           if name and len(name) > 3 and not name.startswith('http') and name not in ['/', 'home', 'index']]
        
        if len(meaningful_names) > 0:
            return {
                'check': 'Page Name Detection',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Meaningful pageNames found: {meaningful_names[:3]}"],
                'recommendation': 'PageName is properly configured'
            }
        elif len(pagenames_found) > 0:
            return {
                'check': 'Page Name Detection',
                'status': 'WARN',
                'issue': 'Generic pageNames detected',
                'evidence': [f"PageNames found but not meaningful: {pagenames_found[:3]}"],
                'recommendation': 'Use more descriptive pageName values for better reporting'
            }
        else:
            return {
                'check': 'Page Name Detection',
                'status': 'FAIL',
                'issue': 'No pageName detected in analytics calls',
                'evidence': ['No pageName parameter found in requests'],
                'recommendation': 'Implement pageName tracking for page identification'
            }
    
    async def _check_rsids(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for Report Suite IDs (RSID)"""
        
        rsids_found = set()
        
        for event in analytics_events:
            url = event.get('url', '')
            # Extract RSID from b/ss/ URL path
            match = re.search(r'/b/ss/([^/]+)/', url)
            if match:
                rsid = match.group(1)
                rsids_found.add(rsid)
        
        rsid_count = len(rsids_found)
        
        if rsid_count == 1:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Single RSID detected: {list(rsids_found)[0]}"],
                'recommendation': 'RSID configuration is correct'
            }
        elif rsid_count > 1:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'WARN',
                'issue': f"Multiple RSIDs detected ({rsid_count})",
                'evidence': [f"RSIDs: {list(rsids_found)}"],
                'recommendation': 'Verify that multiple RSIDs are intentional for multi-suite tagging'
            }
        else:
            return {
                'check': 'Suite IDs / RSID',
                'status': 'FAIL',
                'issue': 'No RSID detected in analytics calls',
                'evidence': ['No b/ss/ requests with RSID found'],
                'recommendation': 'Verify analytics implementation and RSID configuration'
            }
    
    async def _check_multiple_server_calls(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for multiple duplicate server calls"""
        
        # Count page view calls (s.t() calls)
        pageview_calls = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check if it's a page view call (not link tracking)
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Page view calls have pageName but no pe (page event) parameter
                if 'pe' not in params and 'pev2' not in params:
                    pageview_calls.append(event)
        
        call_count = len(pageview_calls)
        
        if call_count == 1:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Single page view call detected"],
                'recommendation': 'Server call configuration is optimal'
            }
        elif call_count > 1:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'WARN',
                'issue': f"Multiple page view calls detected ({call_count})",
                'evidence': [f"Page view calls: {call_count}"],
                'recommendation': 'Review implementation to prevent duplicate s.t() calls on page load'
            }
        else:
            return {
                'check': 'Multiple Server Call Check',
                'status': 'FAIL',
                'issue': 'No page view calls detected',
                'evidence': ['No s.t() page view calls found'],
                'recommendation': 'Implement s.t() call for page view tracking'
            }
    
    async def _check_tag_managers(self, page: Page, page_content: str, network_requests: List[Dict]) -> Dict[str, Any]:
        """Check for Tag Management Systems (Adobe Launch, GTM, etc.)"""
        
        tag_managers = []
        
        # Check for Adobe Launch
        if re.search(r'launch-[a-zA-Z0-9-]+\.min\.js', page_content, re.IGNORECASE) or \
           any('assets.adobedtm.com' in req.get('url', '') for req in network_requests):
            tag_managers.append('Adobe Launch')
        
        # Check for Google Tag Manager
        if re.search(r'googletagmanager\.com/gtm\.js', page_content, re.IGNORECASE) or \
           any('googletagmanager.com' in req.get('url', '') for req in network_requests):
            tag_managers.append('Google Tag Manager')
        
        # Check for Tealium
        if re.search(r'tealium', page_content, re.IGNORECASE):
            tag_managers.append('Tealium')
        
        if len(tag_managers) > 0:
            status = 'WARN' if len(tag_managers) > 1 else 'PASS'
            issue = f"Multiple tag managers detected ({len(tag_managers)})" if len(tag_managers) > 1 else None
            
            return {
                'check': 'Tag Manager Detection',
                'status': status,
                'issue': issue,
                'evidence': [f"Tag managers: {', '.join(tag_managers)}"],
                'recommendation': 'Use single tag manager to avoid conflicts' if len(tag_managers) > 1 else 'Tag manager properly configured'
            }
        else:
            return {
                'check': 'Tag Manager Detection',
                'status': 'WARN',
                'issue': 'No tag manager detected',
                'evidence': ['No tag management system found'],
                'recommendation': 'Consider implementing a tag management system for easier tag deployment'
            }


    
    # ==================== TECHNICAL RECOMMENDATION CHECK IMPLEMENTATIONS ====================
    
    async def _check_error_page_404(self, page: Page, page_content: str, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for proper 404 error page tagging"""
        
        # Check if this is a 404 page
        is_404 = False
        
        # Method 1: Check page title
        try:
            title = await page.title()
            if '404' in title or 'not found' in title.lower() or 'error' in title.lower():
                is_404 = True
        except:
            pass
        
        # Method 2: Check page content
        if re.search(r'\b(404|page not found|not found|error)\b', page_content, re.IGNORECASE):
            is_404 = True
        
        # If not a 404 page, mark as N/A
        if not is_404:
            return {
                'check': 'Error Page 404',
                'status': 'PASS',
                'issue': None,
                'evidence': ['Not an error page'],
                'recommendation': 'N/A - Page is not a 404 error page'
            }
        
        # Check if pageType="errorPage" is set in analytics
        has_error_tagging = False
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for pageType=errorPage
                if 'pageType' in params and 'errorPage' in str(params['pageType']):
                    has_error_tagging = True
                elif 'gt' in params and 'errorPage' in str(params['gt']):
                    has_error_tagging = True
                
                # Check POST data
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    if post_data.get('pageType') == 'errorPage' or post_data.get('gt') == 'errorPage':
                        has_error_tagging = True
        
        if has_error_tagging:
            return {
                'check': 'Error Page 404',
                'status': 'PASS',
                'issue': None,
                'evidence': ['404 page detected', 'pageType=errorPage is set'],
                'recommendation': 'Error page is properly tagged'
            }
        else:
            return {
                'check': 'Error Page 404',
                'status': 'FAIL',
                'issue': '404 page detected but pageType=errorPage not set',
                'evidence': ['404 page detected', 'pageType=errorPage not found in analytics calls'],
                'recommendation': 'Set pageType="errorPage" on 404 error pages for proper tracking'
            }
    
    # ==================== FORM TRACKING CHECK IMPLEMENTATIONS ====================
    
    async def _check_form_discovery(self, page: Page) -> Dict[str, Any]:
        """Check for form presence on page"""
        
        try:
            # Get all forms on page
            forms = await page.query_selector_all('form')
            form_count = len(forms)
            
            if form_count > 0:
                # Get form details
                form_details = []
                for i, form in enumerate(forms[:5]):  # Limit to first 5
                    try:
                        form_id = await form.get_attribute('id') or f'form-{i+1}'
                        form_name = await form.get_attribute('name') or 'unnamed'
                        form_details.append(f"{form_id} ({form_name})")
                    except:
                        pass
                
                return {
                    'check': 'Form Discovery',
                    'status': 'PASS',
                    'issue': None,
                    'evidence': [f"{form_count} form(s) detected", f"Forms: {', '.join(form_details[:3])}"],
                    'recommendation': 'Forms detected - ensure proper form tracking is implemented'
                }
            else:
                return {
                    'check': 'Form Discovery',
                    'status': 'PASS',
                    'issue': None,
                    'evidence': ['No forms detected on this page'],
                    'recommendation': 'N/A - No forms on this page'
                }
        except Exception as e:
            return {
                'check': 'Form Discovery',
                'status': 'UNKNOWN',
                'issue': f'Error checking for forms: {str(e)}',
                'evidence': ['Form detection failed'],
                'recommendation': 'Manual review required'
            }
    
    async def _check_form_load_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form load event tracking"""
        
        # Look for form load events in analytics calls
        form_load_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form load indicators
                if 'formLoad' in url or 'form_load' in url:
                    form_load_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Check for event or eVar containing "formLoad"
                for key, value in params.items():
                    value_str = str(value).lower()
                    if 'formload' in value_str or 'form_load' in value_str or 'form load' in value_str:
                        form_load_events.append(event)
                        break
        
        if len(form_load_events) > 0:
            return {
                'check': 'Form Load',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form load events detected: {len(form_load_events)}"],
                'recommendation': 'Form load tracking is implemented'
            }
        else:
            return {
                'check': 'Form Load',
                'status': 'FAIL',
                'issue': 'No form load events detected',
                'evidence': ['No form load tracking found in analytics calls'],
                'recommendation': 'Implement form load event tracking to capture when forms are displayed'
            }
    
    async def _check_form_start_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form start/interaction event tracking"""
        
        form_start_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form start indicators
                if any(keyword in url.lower() for keyword in ['formstart', 'form_start', 'form start', 'forminteraction']):
                    form_start_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formstart', 'form_start', 'form start', 'form interaction']):
                        form_start_events.append(event)
                        break
        
        if len(form_start_events) > 0:
            return {
                'check': 'Form Start',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form start events detected: {len(form_start_events)}"],
                'recommendation': 'Form start tracking is implemented'
            }
        else:
            return {
                'check': 'Form Start',
                'status': 'FAIL',
                'issue': 'No form start events detected',
                'evidence': ['No form start/interaction tracking found'],
                'recommendation': 'Implement form start event tracking to capture when users begin interacting with forms'
            }
    
    async def _check_form_error_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form error/validation event tracking"""
        
        form_error_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form error indicators
                if any(keyword in url.lower() for keyword in ['formerror', 'form_error', 'formvalidation', 'form_validation']):
                    form_error_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formerror', 'form_error', 'form error', 'validation error']):
                        form_error_events.append(event)
                        break
        
        if len(form_error_events) > 0:
            return {
                'check': 'Form Errors',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form error events detected: {len(form_error_events)}"],
                'recommendation': 'Form error tracking is implemented'
            }
        else:
            return {
                'check': 'Form Errors',
                'status': 'FAIL',
                'issue': 'No form error events detected',
                'evidence': ['No form error/validation tracking found'],
                'recommendation': 'Implement form error event tracking to capture validation errors'
            }
    
    async def _check_form_abandonment_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form abandonment/drop event tracking"""
        
        form_abandon_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form abandonment indicators
                if any(keyword in url.lower() for keyword in ['formabandon', 'form_abandon', 'formdrop', 'form_drop']):
                    form_abandon_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formabandon', 'form_abandon', 'form abandon', 'form drop']):
                        form_abandon_events.append(event)
                        break
        
        if len(form_abandon_events) > 0:
            return {
                'check': 'Form Abandonment',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form abandonment events detected: {len(form_abandon_events)}"],
                'recommendation': 'Form abandonment tracking is implemented'
            }
        else:
            return {
                'check': 'Form Abandonment',
                'status': 'FAIL',
                'issue': 'No form abandonment events detected',
                'evidence': ['No form abandonment tracking found'],
                'recommendation': 'Implement form abandonment event tracking to capture when users leave forms incomplete'
            }
    
    async def _check_form_completion_events(self, analytics_events: List[Dict]) -> Dict[str, Any]:
        """Check for form completion/submission event tracking"""
        
        form_complete_events = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check for form completion indicators
                if any(keyword in url.lower() for keyword in ['formcomplete', 'form_complete', 'formsubmit', 'form_submit']):
                    form_complete_events.append(event)
                
                # Check parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                for key, value in params.items():
                    value_str = str(value).lower()
                    if any(keyword in value_str for keyword in ['formcomplete', 'form_complete', 'form complete', 'form submit']):
                        form_complete_events.append(event)
                        break
        
        if len(form_complete_events) > 0:
            return {
                'check': 'Form Completion',
                'status': 'PASS',
                'issue': None,
                'evidence': [f"Form completion events detected: {len(form_complete_events)}"],
                'recommendation': 'Form completion tracking is implemented'
            }
        else:
            return {
                'check': 'Form Completion',
                'status': 'FAIL',
                'issue': 'No form completion events detected',
                'evidence': ['No form completion tracking found'],
                'recommendation': 'Implement form completion event tracking to capture successful form submissions'
            }
    
    # ==================== INTERACTION TRACKING CHECK IMPLEMENTATIONS ====================
    
    async def _check_scroll_events(self, page: Page, analytics_events: List[Dict]) -> Dict[str, Any]:
        """
        Check for scroll depth tracking using logic from scroll_logic/scroll_depth_analyzer.py
        Implements comprehensive scroll detection for Adobe Analytics, GTM/GA, and WebSDK
        """
        
        scroll_events = []
        thresholds_detected = set()
        
        # Check for scroll depth tracking in analytics calls
        for event in analytics_events:
            url = event.get('url', '')
            
            # Adobe Analytics scroll detection
            if '/b/ss/' in url:
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Method 1: Check for scroll-related link tracking (pe=lnk_o with scroll in linkName)
                if params.get('pe', [''])[0] == 'lnk_o':
                    link_name = params.get('pev2', [''])[0].lower()
                    if 'scroll' in link_name:
                        scroll_events.append(event)
                        # Extract threshold if present
                        threshold_match = re.search(r'(\d+)%?', link_name)
                        if threshold_match:
                            thresholds_detected.add(int(threshold_match.group(1)))
                
                # Method 2: Check for getPercentPageViewed plugin parameters
                scroll_params = ['initialPercent', 'highestPercent', 'foldsAvailable', 'foldsSeen', 'finalPercent']
                if any(param in url for param in scroll_params):
                    scroll_events.append(event)
                    if 'highestPercent' in params:
                        try:
                            threshold = int(params['highestPercent'][0])
                            thresholds_detected.add(threshold)
                        except:
                            pass
                
                # Method 3: Check eVars/props for scroll depth values
                for key, value in params.items():
                    if key.startswith(('eVar', 'v', 'c', 'prop')):
                        value_str = str(value).lower()
                        if 'scroll' in value_str or 'depth' in value_str:
                            scroll_events.append(event)
                            # Extract percentages
                            percent_matches = re.findall(r'(\d+)%', value_str)
                            thresholds_detected.update([int(p) for p in percent_matches])
            
            # GTM/GA scroll detection
            elif any(domain in url for domain in ['google-analytics.com', 'googletagmanager.com']):
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                # Method 1: GA4 event name
                event_name = params.get('en', params.get('event_name', ['']))[0]
                if 'scroll' in event_name.lower():
                    scroll_events.append(event)
                
                # Method 2: Check for percent_scrolled parameter
                for key in params.keys():
                    if 'percent_scrolled' in key.lower() or 'scroll_depth' in key.lower():
                        scroll_events.append(event)
                        break
                
                # Method 3: Universal Analytics - event category/action/label
                event_action = params.get('ea', params.get('event_action', ['']))[0]
                event_category = params.get('ec', params.get('event_category', ['']))[0]
                if 'scroll' in event_action.lower() or 'scroll' in event_category.lower():
                    scroll_events.append(event)
            
            # WebSDK scroll detection
            elif any(domain in url for domain in ['edge.adobedc.net', 'adobedc.net']):
                # Check for WebSDK scroll events in post data
                post_data = event.get('post_data', {})
                if isinstance(post_data, dict):
                    # Look for webInteraction.name containing scroll
                    if 'scroll' in json.dumps(post_data).lower():
                        scroll_events.append(event)
        
        # Results
        if len(scroll_events) > 0:
            evidence = [
                f"Scroll events detected: {len(scroll_events)}",
            ]
            if thresholds_detected:
                evidence.append(f"Thresholds: {sorted(list(thresholds_detected))}")
            
            return {
                'check': 'Scroll Event Detection',
                'status': 'PASS',
                'issue': None,
                'evidence': evidence,
                'recommendation': 'Scroll depth tracking is properly implemented'
            }
        else:
            return {
                'check': 'Scroll Event Detection',
                'status': 'FAIL',
                'issue': 'No scroll depth tracking detected',
                'evidence': ['No scroll events found in analytics calls'],
                'recommendation': 'Implement scroll depth tracking to measure content engagement (recommended thresholds: 25%, 50%, 75%, 100%)'
            }

